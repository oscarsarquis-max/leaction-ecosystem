"""Libera fornada de pedido autoaceito cujo Pix não foi pago no prazo."""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domain.actionhub_client import HubUnavailableError, lookup_amount_checkout
from app.domain.capacity import utc_now
from app.domain.orders import cancel_order
from app.domain.schedule import ensure_schedule_settings
from app.domain.web_push import enqueue_event_pushes
from app.models.orders import Order, OrderStatusHistory
from app.models.payments import PaymentRecord

LOG = logging.getLogger("lojadepaes.payments")
REASON = "Pix não pago em 2 h"
ACTOR = "system:payment-timeout"
PAID = frozenset({"paid", "partially_refunded", "refunded"})


def _timeout_minutes(session: Session) -> int:
    settings = ensure_schedule_settings(session)
    value = int(getattr(settings, "pix_unpaid_timeout_minutes", 120) or 120)
    return max(15, min(value, 1440))


def _auto_accepted(session: Session, order_id) -> bool:
    row = session.scalar(
        select(OrderStatusHistory)
        .where(
            OrderStatusHistory.order_id == order_id,
            OrderStatusHistory.to_status == "confirmed",
        )
        .order_by(OrderStatusHistory.created_at.asc())
    )
    return row is not None and row.actor_ref == "system:auto-accept"


def _locally_paid(session: Session, order_id) -> bool:
    rows = session.scalars(select(PaymentRecord).where(PaymentRecord.order_id == order_id))
    return any(item.financial_status in PAID for item in rows)


def _hub_paid(settings: Settings, session: Session, order_id) -> bool | None:
    records = list(
        session.scalars(
            select(PaymentRecord).where(
                PaymentRecord.order_id == order_id,
                PaymentRecord.idempotency_key.is_not(None),
            )
        )
    )
    if not records:
        return False
    saw_lookup = False
    for record in records:
        if not record.idempotency_key:
            continue
        try:
            result = lookup_amount_checkout(settings, payment_request_id=record.idempotency_key)
        except HubUnavailableError:
            LOG.warning("hub indisponivel ao conferir pix order=%s", order_id)
            return None
        saw_lookup = True
        if result is None:
            continue
        status = str(result.status or "").upper()
        provider = str(result.provider_status or "").lower()
        if status == "PAID" or provider in {"approved", "accredited"}:
            return True
        if (result.paid_amount_cents or 0) > 0:
            return True
    return False if saw_lookup or not records else False


def release_unpaid_auto_accepted(session: Session, settings: Settings) -> int:
    minutes = _timeout_minutes(session)
    cutoff = utc_now() - timedelta(minutes=minutes)
    orders = list(
        session.scalars(
            select(Order).where(
                Order.status == "confirmed",
                Order.confirmed_at.is_not(None),
                Order.confirmed_at <= cutoff,
            )
        )
    )
    released = 0
    for order in orders:
        if not _auto_accepted(session, order.id):
            continue
        if _locally_paid(session, order.id):
            continue
        hub = _hub_paid(settings, session, order.id)
        if hub is None or hub is True:
            continue
        cancel_order(session, order.id, REASON, actor_ref=ACTOR)
        enqueue_event_pushes(
            session,
            settings,
            event_key=f"pix-timeout:{order.id}",
            kind="pix_timeout_admin",
            order_id=order.id,
            date_request_id=None,
            title="Loja de Pães — Pix não pago",
            body=f"Pedido {order.public_reference} liberado: Pix não pago",
        )
        released += 1
    return released
