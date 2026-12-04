from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domain.bakery_time import bakery_now
from app.domain.capacity import utc_now
from app.domain.cpf import mask_cpf
from app.domain.errors import ConfirmationError, ConflictError, NotFoundError
from app.domain.house_fidelity import (
    campaign_is_publicly_active,
    current_campaign,
    cycle_of,
    order_lines_qualify_for_stamp,
    real_balance,
)
from app.domain.house_fidelity_ledger import (
    CLOSED_STATUSES,
    _payments,
    bread_net_paid,
    closed_at,
    order_is_redemption,
    reconcile_order,
)
from app.models.customers import CustomerAccount
from app.models.enums import OrderStatus
from app.models.house_fidelity import (
    HouseFidelityAdjustment,
    HouseFidelityCredit,
    HouseFidelityEvent,
)
from app.models.orders import Order


def _month_qualifies(session: Session, campaign_id, account_id, year: int, month: int) -> int:
    return len(
        list(
            session.scalars(
                select(HouseFidelityEvent).where(
                    HouseFidelityEvent.campaign_id == campaign_id,
                    HouseFidelityEvent.account_id == account_id,
                    HouseFidelityEvent.kind == "qualify",
                    HouseFidelityEvent.status == "applied",
                    HouseFidelityEvent.cycle_year == year,
                    HouseFidelityEvent.cycle_month == month,
                )
            )
        )
    )


def _credit_block_reason(status: str) -> str | None:
    if status == "available":
        return None
    if status == "used":
        return "Este crédito já foi usado e não volta para o saldo."
    if status == "reserved":
        return "Este crédito está reservado em um pedido e não pode ser revertido agora."
    return "Este crédito já foi revertido."


def _credits_by_status(session: Session, campaign_id, account_id) -> dict[str, int]:
    rows = list(
        session.scalars(
            select(HouseFidelityCredit).where(
                HouseFidelityCredit.campaign_id == campaign_id,
                HouseFidelityCredit.account_id == account_id,
            )
        )
    )
    counts = {"available": 0, "reserved": 0, "used": 0, "returned": 0}
    for row in rows:
        if row.status in counts:
            counts[row.status] += 1
    return counts


def list_participants(
    session: Session,
    settings: Settings,
    *,
    query: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict:
    campaign = current_campaign(session)
    now = bakery_now(settings)
    year, month = cycle_of(settings, now)
    filters = []
    cleaned = query.strip()
    digits = "".join(ch for ch in cleaned if ch.isdigit())
    cpf_query = len(digits) >= 11
    if cpf_query:
        return {
            "items": [],
            "page": max(1, page),
            "page_size": min(50, max(1, page_size)),
            "total": 0,
            "campaign_status": None if campaign is None else campaign.status,
            "campaign_active": campaign_is_publicly_active(settings, campaign),
            "starts_at": None
            if campaign is None or campaign.starts_at is None
            else campaign.starts_at.isoformat(),
            "rules_version": None if campaign is None else campaign.rules_version,
            "search_note": "Busque por nome ou e-mail. O CPF não entra na busca.",
        }
    if cleaned:
        like = f"%{cleaned}%"
        filters.append(
            or_(
                CustomerAccount.name.ilike(like),
                CustomerAccount.email.ilike(like),
            )
        )
    count_stmt = select(func.count()).select_from(CustomerAccount)
    stmt = select(CustomerAccount).order_by(CustomerAccount.created_at.desc())
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)
    total = session.scalar(count_stmt) or 0
    page = max(1, page)
    page_size = min(50, max(1, page_size))
    accounts = list(session.scalars(stmt.offset((page - 1) * page_size).limit(page_size)))
    items = []
    for account in accounts:
        qualifies = 0
        available = 0
        if campaign is not None:
            qualifies = _month_qualifies(session, campaign.id, account.id, year, month)
            available = _credits_by_status(session, campaign.id, account.id)["available"]
        items.append(
            {
                "id": str(account.id),
                "name": account.name,
                "email": account.email,
                "cpf_masked": mask_cpf(account.cpf_last2),
                "verified": account.email_verified_at is not None,
                "valid_orders": qualifies,
                "valid_orders_month": qualifies,
                "credits_available": available,
            }
        )
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "campaign_status": None if campaign is None else campaign.status,
        "campaign_active": campaign_is_publicly_active(settings, campaign),
        "starts_at": None
        if campaign is None or campaign.starts_at is None
        else campaign.starts_at.isoformat(),
        "rules_version": None if campaign is None else campaign.rules_version,
    }


def participant_detail(session: Session, settings: Settings, account_id: str) -> dict:
    campaign = current_campaign(session)
    account = session.get(CustomerAccount, UUID(account_id))
    if account is None:
        raise NotFoundError("participante não encontrado")
    now = bakery_now(settings)
    year, month = cycle_of(settings, now)
    qualifies = 0
    counts = {"available": 0, "reserved": 0, "used": 0, "returned": 0}
    credits = []
    history = []
    progress = None
    if campaign is not None:
        qualifies = _month_qualifies(session, campaign.id, account.id, year, month)
        counts = _credits_by_status(session, campaign.id, account.id)
        if account.email_verified_at is not None:
            progress = real_balance(session, settings, account.id, campaign)
        for credit in session.scalars(
            select(HouseFidelityCredit)
            .where(
                HouseFidelityCredit.campaign_id == campaign.id,
                HouseFidelityCredit.account_id == account.id,
            )
            .order_by(HouseFidelityCredit.created_at.desc())
        ):
            credits.append(
                {
                    "id": str(credit.id),
                    "status": credit.status,
                    "cycle_year": credit.cycle_year,
                    "cycle_month": credit.cycle_month,
                    "created_at": credit.created_at.isoformat() if credit.created_at else None,
                    "reversible": credit.status == "available",
                    "block_reason": _credit_block_reason(credit.status),
                }
            )
        for event in session.scalars(
            select(HouseFidelityEvent)
            .where(
                HouseFidelityEvent.campaign_id == campaign.id,
                HouseFidelityEvent.account_id == account.id,
            )
            .order_by(HouseFidelityEvent.created_at.desc())
        ):
            history.append(
                {
                    "id": str(event.id),
                    "kind": event.kind,
                    "status": event.status,
                    "reason": event.reason,
                    "actor_ref": event.actor_ref,
                    "at": event.created_at.isoformat() if event.created_at else None,
                }
            )
        for row in session.scalars(
            select(HouseFidelityAdjustment)
            .where(
                HouseFidelityAdjustment.campaign_id == campaign.id,
                HouseFidelityAdjustment.account_id == account.id,
            )
            .order_by(HouseFidelityAdjustment.created_at.desc())
        ):
            history.append(
                {
                    "id": str(row.id),
                    "kind": f"adjustment_{row.kind}",
                    "status": "recorded",
                    "reason": row.reason,
                    "actor_ref": row.actor_ref,
                    "at": row.created_at.isoformat() if row.created_at else None,
                }
            )
        history.sort(key=lambda item: item.get("at") or "", reverse=True)
    from app.domain.house_fidelity_ledger import qualify_block_reason

    month_orders = []
    manual_adjustments = [row for row in history if str(row.get("kind", "")).startswith("adjustment_")]
    if campaign is not None:
        for order in session.scalars(
            select(Order)
            .where(Order.fidelity_account_id == account.id)
            .order_by(Order.created_at.desc())
        ):
            event = session.scalar(
                select(HouseFidelityEvent).where(
                    HouseFidelityEvent.campaign_id == campaign.id,
                    HouseFidelityEvent.order_id == order.id,
                    HouseFidelityEvent.kind == "qualify",
                )
            )
            in_month = bool(
                event is not None
                and event.status == "applied"
                and event.cycle_year == year
                and event.cycle_month == month
            )
            month_orders.append(
                {
                    "public_reference": order.public_reference,
                    "status": order.status,
                    "stamped": bool(event is not None and event.status == "applied"),
                    "in_current_month": in_month,
                    "block_reason": None
                    if event is not None and event.status == "applied"
                    else qualify_block_reason(session, order, _payments(session, order)),
                }
            )
    return {
        "id": str(account.id),
        "name": account.name,
        "email": account.email,
        "cpf_masked": mask_cpf(account.cpf_last2),
        "verified": account.email_verified_at is not None,
        "valid_orders_month": qualifies,
        "credits": counts,
        "credits_available": counts["available"],
        "progress": progress,
        "credit_rows": credits,
        "history": history,
        "month_orders": month_orders,
        "manual_adjustments": manual_adjustments,
        "manual_adjustments_count": len(manual_adjustments),
        "can_grant": account.email_verified_at is not None and campaign is not None,
        "grant_block_reason": None
        if account.email_verified_at is not None
        else "Só é possível conceder crédito a um cadastro com e-mail verificado.",
        "unlinked_orders": _unlinked_orders(session, account, campaign),
    }


def _countable_now(session: Session, order: Order, records) -> bool:
    """As regras de can_qualify, como se a compra já estivesse ligada a este cadastro."""
    if closed_at(order) is None or order.status == OrderStatus.CANCELLED.value:
        return False
    if not order_lines_qualify_for_stamp(session, order):
        return False
    if order_is_redemption(order) and (order.total_cents or 0) <= (order.delivery_fee_cents or 0):
        return False
    return bread_net_paid(order, records) > 0


def _status_label(order: Order, records) -> str:
    commercial = "Aceito" if order.status in CLOSED_STATUSES else "Aberto"
    payment = "Pago" if bread_net_paid(order, records) > 0 else "Pagamento pendente"
    return f"{commercial} · {payment}"


def _unlinked_note(session: Session, order: Order, records) -> str:
    if order_is_redemption(order) and (order.total_cents or 0) <= (order.delivery_fee_cents or 0):
        return "Resgate não gera carimbo."
    if not order_lines_qualify_for_stamp(session, order):
        return "Este pedido não tem pão da vitrine que gere carimbo."
    accepted = closed_at(order) is not None
    paid = bread_net_paid(order, records) > 0
    if not accepted and not paid:
        return "Conta quando a Loja aceitar e o pagamento for confirmado."
    if not accepted:
        return "O carimbo abre depois do aceite de A Loja."
    if not paid:
        return "Pagamento ainda não confirmado."
    return "Esta compra ainda não pode contar ponto."


def _unlinked_orders(session: Session, account: CustomerAccount, campaign) -> list[dict]:
    if campaign is None or campaign.starts_at is None or not account.email:
        return []
    orders = list(
        session.scalars(
            select(Order)
            .where(
                func.lower(Order.customer_email) == account.email.strip().lower(),
                Order.fidelity_account_id.is_(None),
                Order.status != OrderStatus.CANCELLED.value,
                Order.order_kind != "redemption",
                Order.fidelity_credit_id.is_(None),
                Order.created_at >= campaign.starts_at,
            )
            .order_by(Order.created_at.desc())
            .limit(20)
        )
    )
    rows = []
    for order in orders:
        records = _payments(session, order)
        countable = _countable_now(session, order, records)
        rows.append(
            {
                "public_reference": order.public_reference,
                "requested_date": (
                    order.requested_date.isoformat() if order.requested_date else None
                ),
                "status_label": _status_label(order, records),
                "countable_now": countable,
                "note": None if countable else _unlinked_note(session, order, records),
            }
        )
    return rows


def link_unlinked_order(
    session: Session,
    settings: Settings,
    *,
    account_id: str,
    public_reference: str,
    actor_ref: str,
) -> dict:
    from app.domain.customer_identity import _ensure_enrollment

    account = session.get(CustomerAccount, UUID(account_id))
    if account is None:
        raise NotFoundError("participante não encontrado")
    if account.email_verified_at is None:
        raise ConfirmationError("Só é possível contar ponto de um cadastro com e-mail verificado.")
    campaign = current_campaign(session)
    if campaign is None or not campaign_is_publicly_active(settings, campaign):
        raise ConfirmationError("a fidelidade da casa ainda não está em vigor")
    reference = public_reference.strip()
    order = session.scalar(select(Order).where(Order.public_reference == reference))
    if order is None:
        raise NotFoundError("compra não encontrada")
    order_email = (order.customer_email or "").strip().lower()
    account_email = (account.email or "").strip().lower()
    if not order_email or order_email != account_email:
        raise ConflictError("Esta compra foi feita com outro e-mail.")
    if order.fidelity_account_id is not None and order.fidelity_account_id != account.id:
        raise ConflictError("Esta compra já está ligada a outro cadastro.")
    if order.status == OrderStatus.CANCELLED.value:
        raise ConfirmationError("Pedido cancelado não pontua.")
    if order_is_redemption(order):
        raise ConfirmationError("Resgate não gera carimbo.")
    if (
        campaign.starts_at is None
        or order.created_at is None
        or order.created_at < campaign.starts_at
    ):
        raise ConfirmationError("Esta compra é de antes da campanha.")
    order.fidelity_opt_in = True
    order.fidelity_account_id = account.id
    order.fidelity_campaign_id = campaign.id
    order.fidelity_rules_version = campaign.rules_version
    _ensure_enrollment(session, settings, account)
    session.flush()
    reconcile_order(session, settings, order)
    reason = f"Compra {order.public_reference} ligada no backoffice"
    already = session.scalar(
        select(HouseFidelityAdjustment.id).where(
            HouseFidelityAdjustment.campaign_id == campaign.id,
            HouseFidelityAdjustment.account_id == account.id,
            HouseFidelityAdjustment.kind == "link_order",
            HouseFidelityAdjustment.reason == reason,
        )
    )
    if already is None:
        session.add(
            HouseFidelityAdjustment(
                campaign_id=campaign.id,
                account_id=account.id,
                kind="link_order",
                reason=reason,
                actor_ref=actor_ref,
            )
        )
    session.flush()
    stamped = (
        session.scalar(
            select(HouseFidelityEvent.id).where(
                HouseFidelityEvent.campaign_id == campaign.id,
                HouseFidelityEvent.order_id == order.id,
                HouseFidelityEvent.kind == "qualify",
                HouseFidelityEvent.status == "applied",
            )
        )
        is not None
    )
    if stamped:
        message = f"Ponto contado para a compra {order.public_reference}."
    else:
        message = (
            f"Compra {order.public_reference} ligada. "
            "O ponto entra quando a Loja aceitar e o pagamento for confirmado."
        )
    return {"ok": True, "stamped": stamped, "message": message}


def apply_manual_adjustment(
    session: Session,
    settings: Settings,
    *,
    account_id: str,
    kind: str,
    reason: str,
    actor_ref: str,
    credit_id: str | None = None,
) -> dict:
    cleaned = reason.strip()
    if len(cleaned) < 3:
        raise ConfirmationError("informe por que este ajuste está sendo feito")
    campaign = current_campaign(session)
    if campaign is None:
        raise ConfirmationError("campanha não encontrada")
    account = session.get(CustomerAccount, UUID(account_id))
    if account is None:
        raise NotFoundError("participante não encontrado")
    if account.email_verified_at is None:
        raise ConfirmationError("só é possível ajustar um participante com e-mail verificado")
    now = bakery_now(settings)
    if kind == "grant":
        event = HouseFidelityEvent(
            campaign_id=campaign.id,
            account_id=account.id,
            kind="manual_grant",
            status="applied",
            cycle_year=now.year,
            cycle_month=now.month,
            eligible_at=now,
            reason=cleaned,
            actor_ref=actor_ref,
        )
        session.add(event)
        session.flush()
        existing = list(
            session.scalars(
                select(HouseFidelityCredit).where(
                    HouseFidelityCredit.campaign_id == campaign.id,
                    HouseFidelityCredit.account_id == account.id,
                    HouseFidelityCredit.cycle_year == now.year,
                    HouseFidelityCredit.cycle_month == now.month,
                )
            )
        )
        session.add(
            HouseFidelityCredit(
                campaign_id=campaign.id,
                account_id=account.id,
                source_event_id=event.id,
                cycle_year=now.year,
                cycle_month=now.month,
                group_index=max([row.group_index for row in existing], default=-1) + 1,
                status="available",
            )
        )
        session.add(
            HouseFidelityAdjustment(
                campaign_id=campaign.id,
                account_id=account.id,
                kind="grant",
                reason=cleaned,
                actor_ref=actor_ref,
            )
        )
        session.flush()
        return {"ok": True, "kind": "grant"}
    if kind != "reverse":
        raise ConfirmationError("ajuste não reconhecido")
    if not credit_id:
        raise ConfirmationError("escolha o crédito que será revertido")
    credit = session.get(HouseFidelityCredit, UUID(credit_id))
    if credit is None or credit.account_id != account.id or credit.campaign_id != campaign.id:
        raise NotFoundError("crédito não encontrado")
    if credit.status == "used":
        raise ConfirmationError(
            "crédito já usado não volta para o saldo e não altera a cobrança do pedido"
        )
    if credit.status == "reserved":
        raise ConfirmationError("crédito reservado em um pedido não pode ser revertido agora")
    if credit.status != "available":
        raise ConfirmationError("este crédito não está disponível para reversão")
    event = HouseFidelityEvent(
        campaign_id=campaign.id,
        account_id=account.id,
        kind="manual_reverse",
        status="applied",
        cycle_year=credit.cycle_year,
        cycle_month=credit.cycle_month,
        eligible_at=utc_now(),
        reason=cleaned,
        actor_ref=actor_ref,
    )
    session.add(event)
    credit.status = "returned"
    session.add(
        HouseFidelityAdjustment(
            campaign_id=campaign.id,
            account_id=account.id,
            kind="reverse",
            reason=cleaned,
            actor_ref=actor_ref,
        )
    )
    session.flush()
    return {"ok": True, "kind": "reverse"}
