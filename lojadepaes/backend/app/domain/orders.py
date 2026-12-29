from __future__ import annotations

import secrets
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import NoResultFound
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.capacity import (
    dough_limit_for,
    lock_batch_and_slot,
    occupied_batch_dough_units,
    occupied_batch_units,
    occupied_slot_units,
    utc_now,
)
from app.domain.catalog_rules import assert_item_sellable
from app.domain.email_outbox import enqueue_order_email
from app.domain.errors import (
    ConfirmationError,
    NotFoundError,
    TransitionError,
    UnpaidProductionError,
)
from app.domain.schedule import exception_history_reason, occupy_capacity
from app.models.enums import ALLOWED_TRANSITIONS, OrderStatus
from app.models.orders import (
    Order,
    OrderInternalNote,
    OrderItem,
    OrderItemIngredient,
    OrderStatusHistory,
)
from app.models.production import FulfillmentSlot, ProductionBatch


def new_public_reference() -> str:
    return "LP" + secrets.token_hex(5).upper()


def _lock_order(session: Session, order_id: UUID) -> Order:
    try:
        return session.execute(
            select(Order).where(Order.id == order_id).with_for_update()
        ).scalar_one()
    except NoResultFound as exc:
        raise NotFoundError("pedido não encontrado") from exc


def _require_transition(current: str, target: str) -> None:
    allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise TransitionError(f"transição {current} → {target} não permitida")


def _append_history(
    session: Session,
    order: Order,
    to_status: str,
    reason: str | None,
    actor_ref: str | None = None,
) -> None:
    session.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=order.status,
            to_status=to_status,
            reason=reason,
            actor_ref=actor_ref,
        )
    )


DELIVERY_REQUIRED_FIELDS = (
    ("delivery_street", "rua"),
    ("delivery_number", "número"),
    ("delivery_district", "bairro"),
    ("delivery_city", "cidade"),
    ("delivery_state", "estado"),
    ("delivery_postal_code", "CEP"),
)


def _delivery_complete(order: Order) -> bool:
    return all(getattr(order, field) for field, _label in DELIVERY_REQUIRED_FIELDS)


def delivery_missing_fields(order: Order) -> list[str]:
    return [label for field, label in DELIVERY_REQUIRED_FIELDS if not getattr(order, field)]


def delivery_has_any_field(order: Order) -> bool:
    extra = (order.delivery_complement or "").strip()
    return bool(extra) or any(getattr(order, field) for field, _label in DELIVERY_REQUIRED_FIELDS)


def order_delivery_pending(order: Order) -> bool:
    return order.fulfillment_modality == "delivery" and not _delivery_complete(order)


def confirm_order(session: Session, order_id: UUID, *, actor_ref: str | None = None) -> Order:
    """Confirma reserva de capacidade. Idempotente se o pedido já está confirmado ou além."""
    order = _lock_order(session, order_id)
    if order.status in {
        OrderStatus.CONFIRMED.value,
        OrderStatus.IN_PRODUCTION.value,
        OrderStatus.READY.value,
        OrderStatus.COMPLETED.value,
    }:
        return order
    if order.status == OrderStatus.CANCELLED.value:
        raise TransitionError("pedido cancelado não pode ser confirmado")
    _require_transition(order.status, OrderStatus.CONFIRMED.value)

    if order.status == OrderStatus.SUBMITTED.value:
        from app.domain.adaptations import accept_pending_preferences, assert_adaptations_resolved

        accept_pending_preferences(session, order.id, actor_ref)
        assert_adaptations_resolved(session, order.id)
        warnings = occupy_capacity(session, get_settings(), order)
        now = utc_now()
        _append_history(
            session,
            order,
            OrderStatus.CONFIRMED.value,
            exception_history_reason(warnings),
            actor_ref,
        )
        order.status = OrderStatus.CONFIRMED.value
        order.confirmed_at = now
        session.flush()
        enqueue_order_email(session, get_settings(), order, "order_accepted")
        session.flush()
        from app.domain.crm_tracking import emit_order_fact

        emit_order_fact(session, get_settings(), order, "pedido_aceitar", situacao="confirmed")
        _reconcile_fidelity(session, order)
        return order

    if order.fulfillment_slot_id is None:
        raise ConfirmationError("janela de recebimento ausente")
    slot = session.get(FulfillmentSlot, order.fulfillment_slot_id)
    if slot is None:
        raise ConfirmationError("janela de recebimento inválida")
    batch = lock_batch_and_slot(session, slot)

    _validate_slot_and_batch(order, slot, batch)
    items = session.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    if not items:
        raise ConfirmationError("pedido sem itens")

    subtotal = 0
    needed = 0
    dough_needed: dict[UUID, int] = {}
    for item in items:
        dough, shape, extras = assert_item_sellable(session, item)
        if dough.base_price_cents is None:
            raise ConfirmationError("preço da massa não configurado")
        extra_cents = 0
        for ingredient, link in _paired_extras(session, item, extras):
            if ingredient.surcharge_cents is None:
                raise ConfirmationError("acréscimo da inclusão não configurado")
            extra_cents += ingredient.surcharge_cents
            link.name_snapshot = ingredient.name
            link.surcharge_cents = ingredient.surcharge_cents
        unit = dough.base_price_cents + extra_cents
        item.dough_name_snapshot = dough.name
        item.shape_name_snapshot = shape.name
        item.unit_price_cents = unit
        item.line_total_cents = unit * item.quantity
        subtotal += item.line_total_cents
        needed += item.quantity
        dough_needed[dough.id] = dough_needed.get(dough.id, 0) + item.quantity

    if not order.customer_name or not (order.customer_email or order.customer_phone):
        raise ConfirmationError("nome e ao menos um contato são obrigatórios na confirmação")
    if order.fulfillment_modality == "delivery" and not _delivery_complete(order):
        raise ConfirmationError("endereço de entrega incompleto")

    held_batch = occupied_batch_units(session, batch.id, exclude_order_id=order.id)
    held_slot = occupied_slot_units(session, slot.id, exclude_order_id=order.id)
    warnings: list[str] = []
    if held_batch + needed > batch.capacity_units:
        warnings.append("capacidade da fornada esgotada")
    if held_slot + needed > slot.capacity_units:
        warnings.append("capacidade da janela esgotada")
    for dough_id, qty in dough_needed.items():
        limit = dough_limit_for(session, batch.id, dough_id)
        if limit is None:
            continue
        held_dough = occupied_batch_dough_units(
            session, batch.id, dough_id, exclude_order_id=order.id
        )
        if held_dough + qty > limit:
            warnings.append("capacidade da massa nesta fornada esgotada")

    delivery_fee = order.delivery_fee_cents or 0
    discount = order.discount_cents or 0
    order.production_batch_id = batch.id
    order.subtotal_cents = subtotal
    order.delivery_fee_cents = delivery_fee
    order.discount_cents = discount
    order.total_cents = subtotal + delivery_fee - discount
    if order.total_cents < 0:
        raise ConfirmationError("total inválido")
    now = utc_now()
    _append_history(
        session,
        order,
        OrderStatus.CONFIRMED.value,
        exception_history_reason(warnings),
        actor_ref,
    )
    order.status = OrderStatus.CONFIRMED.value
    order.confirmed_at = now
    order.holds_capacity = True
    session.flush()
    from app.domain.crm_tracking import emit_order_fact

    emit_order_fact(session, get_settings(), order, "pedido_aceitar", situacao="confirmed")
    _reconcile_fidelity(session, order)
    return order


def _reconcile_fidelity(session: Session, order: Order) -> None:
    from app.domain.house_fidelity_ledger import reconcile_order

    reconcile_order(session, get_settings(), order)


def _paired_extras(session: Session, item: OrderItem, extras):
    links = session.scalars(
        select(OrderItemIngredient).where(OrderItemIngredient.order_item_id == item.id)
    ).all()
    by_id = {ingredient.id: ingredient for ingredient in extras}
    return [(by_id[link.ingredient_id], link) for link in links]


def _validate_slot_and_batch(order: Order, slot: FulfillmentSlot, batch: ProductionBatch) -> None:
    if not slot.is_active:
        raise ConfirmationError("janela inativa")
    if batch.status != "open":
        raise ConfirmationError("fornada não está aberta para pedidos")
    if order.fulfillment_modality is None:
        raise ConfirmationError("modalidade ausente")
    if order.fulfillment_modality != slot.modality:
        raise ConfirmationError("modalidade incompatível com a janela")
    if slot.starts_at < batch.breads_available_at:
        raise ConfirmationError("janela anterior à disponibilidade da fornada")
    now = utc_now()
    if now > batch.order_deadline_at:
        raise ConfirmationError("prazo de pedidos encerrado")


def cancel_order(
    session: Session,
    order_id: UUID,
    reason: str | None = None,
    *,
    actor_ref: str | None = None,
) -> Order:
    order = _lock_order(session, order_id)
    if order.status == OrderStatus.CANCELLED.value:
        return order
    if order.status == OrderStatus.COMPLETED.value:
        raise TransitionError("pedido concluído não pode ser cancelado")
    _require_transition(order.status, OrderStatus.CANCELLED.value)
    if not reason or not reason.strip():
        raise ConfirmationError("cancelamento exige motivo")
    reason = reason.strip()
    if order.fulfillment_slot_id is not None:
        slot = session.get(FulfillmentSlot, order.fulfillment_slot_id)
        if slot is not None:
            lock_batch_and_slot(session, slot)
    _append_history(session, order, OrderStatus.CANCELLED.value, reason, actor_ref)
    order.status = OrderStatus.CANCELLED.value
    order.cancelled_at = utc_now()
    order.cancellation_reason = reason
    if order.production_started_at is None:
        order.holds_capacity = False
    session.flush()
    from app.core.config import get_settings
    from app.domain.house_fidelity_ledger import consume_or_return_credit, reconcile_order

    settings = get_settings()
    consume_or_return_credit(session, order)
    reconcile_order(session, settings, order)
    _cancel_pending_hub_charges(session, settings, order, actor_ref)
    return order


def _cancel_pending_hub_charges(session: Session, settings, order: Order, actor_ref: str | None) -> None:
    from app.domain.actionhub_client import (
        HubConflictError,
        HubUnavailableError,
        cancel_amount_checkout,
    )
    from app.models.payments import PaymentRecord

    records = list(session.scalars(select(PaymentRecord).where(PaymentRecord.order_id == order.id)))
    for record in records:
        if record.financial_status != "pending" or not record.external_reference:
            continue
        try:
            cancel_amount_checkout(settings, record.external_reference)
            record.financial_status = "cancelled"
            record.sanitized_error = "cobrança cancelada com o pedido"
        except HubConflictError:
            _append_history(
                session,
                order,
                OrderStatus.CANCELLED.value,
                "Hub: pagamento já aprovado; cobrança não cancelada",
                actor_ref,
            )
        except (HubUnavailableError, Exception) as exc:
            _append_history(
                session,
                order,
                OrderStatus.CANCELLED.value,
                f"Hub: falha ao cancelar Pix pendente ({type(exc).__name__})"[:280],
                actor_ref,
            )
    session.flush()


def transition_order(
    session: Session,
    order_id: UUID,
    target: str,
    reason: str | None = None,
    *,
    actor_ref: str | None = None,
    unpaid_exception: bool = False,
) -> Order:
    if target == OrderStatus.CONFIRMED.value:
        return confirm_order(session, order_id, actor_ref=actor_ref)
    if target == OrderStatus.CANCELLED.value:
        return cancel_order(session, order_id, reason, actor_ref=actor_ref)
    if target == OrderStatus.IN_PRODUCTION.value:
        return start_production(
            session,
            order_id,
            actor_ref=actor_ref,
            unpaid_exception=unpaid_exception,
        )
    order = _lock_order(session, order_id)
    if order.status == target:
        return order
    _require_transition(order.status, target)
    now = utc_now()
    _append_history(session, order, target, reason, actor_ref)
    order.status = target
    if target == OrderStatus.READY.value:
        order.ready_at = now
    elif target == OrderStatus.COMPLETED.value:
        order.completed_at = now
        if order.fulfilled_at is None:
            order.fulfilled_at = now
    session.flush()
    if target == OrderStatus.COMPLETED.value:
        from app.core.config import get_settings
        from app.domain.house_fidelity_ledger import consume_or_return_credit, reconcile_order

        settings = get_settings()
        consume_or_return_credit(session, order)
        reconcile_order(session, settings, order)
    return order


DELIVERY_CONFIRMATION_REASON = "entrega confirmada pelo gestor"
MARK_READY_REASON = "marcado pronto pelo gestor"
READY_REPAIR_REASON = (
    "correção assistida: ready não encerrava o atendimento; "
    "operacional de ready para in_production; anterior=ready; novo=in_production"
)


def start_production(
    session: Session,
    order_id: UUID,
    *,
    actor_ref: str | None,
    unpaid_exception: bool = False,
) -> Order:
    """Inicia produção. Pagamento não dispara esta ação; a exceção precisa ser explícita."""
    order = _lock_order(session, order_id)
    if order.status == OrderStatus.IN_PRODUCTION.value:
        return order
    _require_transition(order.status, OrderStatus.IN_PRODUCTION.value)
    from sqlalchemy import select

    from app.domain.order_board import (
        classify_payment,
        observed_financial_label,
        production_clearance,
    )
    from app.models.payments import PaymentRecord

    records = list(
        session.scalars(select(PaymentRecord).where(PaymentRecord.order_id == order.id))
    )
    bucket = classify_payment(order, records)
    clearance = production_clearance(bucket)
    if clearance != "clear" and not unpaid_exception:
        raise UnpaidProductionError(
            public_reference=order.public_reference,
            total_cents=order.total_cents,
            currency=order.currency,
            financial_bucket=bucket,
            financial_label=observed_financial_label(bucket),
            uncertain=clearance == "uncertain",
        )
    reason = None
    if clearance != "clear":
        observed = observed_financial_label(bucket)
        reason = (
            "produção iniciada sem quitação confirmada; "
            f"financeiro observado: {observed} ({bucket})"
        )
    now = utc_now()
    _append_history(session, order, OrderStatus.IN_PRODUCTION.value, reason, actor_ref)
    order.status = OrderStatus.IN_PRODUCTION.value
    order.production_started_at = now
    session.flush()
    return order


def confirm_delivery(
    session: Session,
    order_id: UUID,
    *,
    actor_ref: str | None,
    align_date_to_delivery: bool = False,
    align_origin: str = "customer",
    received_by: str | None = None,
    note: str | None = None,
) -> Order:
    """Entrega explícita. Finalização antiga, sem o carimbo, não vira Entregue."""
    order = _lock_order(session, order_id)
    if order.status == OrderStatus.COMPLETED.value and order.delivery_confirmed_at is not None:
        return order
    if order.status == OrderStatus.COMPLETED.value:
        raise TransitionError(
            "esta finalização antiga não comprova entrega e não pode ser convertida"
        )
    allowed = {OrderStatus.IN_PRODUCTION.value, OrderStatus.READY.value}
    if order.status not in allowed:
        raise TransitionError("a entrega só pode ser confirmada com o pedido em produção")
    now = utc_now()
    _append_history(
        session,
        order,
        OrderStatus.COMPLETED.value,
        DELIVERY_CONFIRMATION_REASON,
        actor_ref,
    )
    order.status = OrderStatus.COMPLETED.value
    order.completed_at = now
    order.delivery_confirmed_at = now
    order.delivery_received_by = received_by
    order.delivery_note = note
    if order.fulfilled_at is None:
        order.fulfilled_at = now
    session.flush()
    from app.core.config import get_settings
    from app.domain.house_fidelity_ledger import consume_or_return_credit, reconcile_order

    settings = get_settings()
    consume_or_return_credit(session, order)
    reconcile_order(session, settings, order)
    if align_date_to_delivery:
        from app.domain.bakery_time import bakery_today, format_short_day
        from app.domain.order_reschedule import reschedule_order

        today = bakery_today(settings)
        previous = order.production_local_date
        if previous is not None and previous != today:
            sense = "antecipada" if today < (order.requested_date or previous) else "adiada"
            who = "a pedido do cliente" if align_origin == "customer" else "pela loja"
            reschedule_order(
                session,
                settings,
                order.id,
                new_date=today,
                reason=(
                    f"fornada registrada ajustada para a data da entrega "
                    f"(era {format_short_day(previous)})"
                ),
                origin=align_origin if align_origin in {"customer", "store"} else "customer",
                actor_ref=actor_ref,
                notify_customer=False,
                record_correction=True,
                reason_prefix=f"Entrega {sense} {who}.",
            )
    return order


def update_delivery_info(
    session: Session,
    order_id: UUID,
    *,
    actor_ref: str | None,
    received_by: str | None,
    note: str | None,
) -> Order:
    """Atualiza quem recebeu e a observação. Não muda status, data nem pagamento."""
    order = _lock_order(session, order_id)
    if order.delivery_confirmed_at is None:
        raise TransitionError("os dados da entrega só podem ser editados depois da confirmação")
    _append_history(session, order, order.status, "Dados da entrega atualizados", actor_ref)
    order.delivery_received_by = received_by
    order.delivery_note = note
    session.flush()
    return order


def correct_ready_to_in_production(
    session: Session, order_id: UUID, *, actor_ref: str
) -> Order:
    """Restaura um pronto sem entrega para em produção. Não mexe em pagamento, aviso ou reserva."""
    order = _lock_order(session, order_id)
    if order.status != OrderStatus.READY.value:
        raise TransitionError("o pedido não está em pronto; correção não aplicada")
    if order.delivery_confirmed_at is not None:
        raise TransitionError("pedido com entrega confirmada não recebe esta correção")
    _append_history(session, order, OrderStatus.IN_PRODUCTION.value, READY_REPAIR_REASON, actor_ref)
    order.status = OrderStatus.IN_PRODUCTION.value
    session.flush()
    return order


def assert_items_immutable_after_confirm(order: Order) -> None:
    if order.status != OrderStatus.DRAFT.value:
        raise ConfirmationError("itens não podem ser alterados após a confirmação")


def add_internal_note(
    session: Session, order_id: UUID, body: str, *, actor_ref: str
) -> OrderInternalNote:
    order = session.get(Order, order_id)
    if order is None:
        raise NotFoundError("pedido não encontrado")
    text = body.strip()
    if not text:
        raise ConfirmationError("nota interna vazia")
    if len(text) > 2000:
        raise ConfirmationError("nota interna excede 2000 caracteres")
    note = OrderInternalNote(order_id=order.id, body=text, author_ref=actor_ref)
    session.add(note)
    session.flush()
    return note
