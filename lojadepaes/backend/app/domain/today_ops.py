"""Painel Hoje e amanhã, horário combinado e avisos do celular."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domain.bakery_time import bakery_now, bakery_today
from app.domain.errors import ConfirmationError, ConflictError, NotFoundError
from app.domain.managerial_exclusion import exclusion_index
from app.domain.order_board import classify_payment
from app.domain.orders import _append_history, order_delivery_pending
from app.domain.schedule import ensure_schedule_settings
from app.domain.storefront_orders import format_preferred_time, parse_preferred_time
from app.domain.web_push import enqueue_event_pushes
from app.models.date_requests import DateRequest
from app.models.enums import OrderStatus
from app.models.orders import Order, OrderItem
from app.models.payments import PaymentRecord
from app.models.products import Product
from app.models.schedule import ScheduleSettings

DELIVERY_STATUSES = (
    OrderStatus.CONFIRMED.value,
    OrderStatus.IN_PRODUCTION.value,
    OrderStatus.READY.value,
    OrderStatus.COMPLETED.value,
)
BAKE_STATUSES = (OrderStatus.CONFIRMED.value, OrderStatus.IN_PRODUCTION.value)
UNPAID_STATUSES = (
    OrderStatus.CONFIRMED.value,
    OrderStatus.IN_PRODUCTION.value,
    OrderStatus.READY.value,
)
_SHORT_WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
REMINDER_DEFAULTS = {
    "evening_enabled": True,
    "evening_time": "20:00",
    "morning_enabled": True,
    "morning_time": "06:00",
    "before_enabled": True,
    "before_minutes": 60,
    "late_enabled": True,
}


def agenda_date_label(value: date) -> str:
    return f"{_SHORT_WEEKDAYS[value.weekday()]} {value.day}/{value.month:02d}"


def customer_short_name(name: str | None) -> str:
    parts = [part for part in (name or "").split() if part]
    if not parts:
        return "Cliente"
    first = parts[0]
    if len(parts) == 1:
        return first
    return f"{first} {parts[-1][0].upper()}."


def reminder_settings_payload(row: ScheduleSettings) -> dict:
    return {
        "evening_enabled": bool(row.reminder_evening_enabled),
        "evening_time": row.reminder_evening_time or "20:00",
        "morning_enabled": bool(row.reminder_morning_enabled),
        "morning_time": row.reminder_morning_time or "06:00",
        "before_enabled": bool(row.reminder_before_enabled),
        "before_minutes": int(row.reminder_before_minutes or 60),
        "late_enabled": bool(row.reminder_late_enabled),
    }


def get_reminder_settings(session: Session) -> dict:
    return reminder_settings_payload(ensure_schedule_settings(session))


def save_reminder_settings(session: Session, payload: dict) -> dict:
    row = ensure_schedule_settings(session)
    evening_time = _clock(payload.get("evening_time"), "20:00")
    morning_time = _clock(payload.get("morning_time"), "06:00")
    minutes = payload.get("before_minutes", 60)
    try:
        minutes = int(minutes)
    except (TypeError, ValueError) as exc:
        raise ConfirmationError("os minutos de antecedência vão de 10 a 240") from exc
    if minutes < 10 or minutes > 240:
        raise ConfirmationError("os minutos de antecedência vão de 10 a 240")
    row.reminder_evening_enabled = bool(payload.get("evening_enabled", True))
    row.reminder_evening_time = evening_time
    row.reminder_morning_enabled = bool(payload.get("morning_enabled", True))
    row.reminder_morning_time = morning_time
    row.reminder_before_enabled = bool(payload.get("before_enabled", True))
    row.reminder_before_minutes = minutes
    row.reminder_late_enabled = bool(payload.get("late_enabled", True))
    session.flush()
    return reminder_settings_payload(row)


def today_board(session: Session, settings: Settings, day: str, *, now: datetime | None = None) -> dict:
    if day not in {"today", "tomorrow"}:
        raise ConfirmationError("informe day=today ou day=tomorrow")
    moment = now or bakery_now(settings)
    target = bakery_today(settings) if day == "today" else bakery_today(settings) + timedelta(days=1)
    if now is not None:
        local_today = moment.date()
        target = local_today if day == "today" else local_today + timedelta(days=1)
    excluded = exclusion_index(session)["orders"]
    orders = [
        row
        for row in session.scalars(
            select(Order).where(
                Order.production_local_date == target,
                Order.status.in_(DELIVERY_STATUSES),
            )
        )
        if row.id not in excluded
    ]
    items_by_order = _items_for(session, [row.id for row in orders])
    payments = _payments_for(session, [row.id for row in orders])
    products = _products_for(session, items_by_order)
    kit_breads = _kit_breads(session)
    deliveries = []
    for order in orders:
        bucket = classify_payment(order, payments.get(order.id, []))
        clock = format_preferred_time(order.preferred_time)
        delivered = order.delivery_confirmed_at is not None or order.status == OrderStatus.COMPLETED.value
        late = (
            day == "today"
            and clock is not None
            and not delivered
            and _time_passed(clock, moment)
        )
        deliveries.append(
            {
                "order_id": str(order.id),
                "reference": order.public_reference,
                "href": f"/admin/pedidos/{order.id}",
                "time": clock,
                "customer": customer_short_name(order.customer_name),
                "modality": order.fulfillment_modality or "pickup",
                "summary": _summary(items_by_order.get(order.id, []), products, kit_breads),
                "payment_label": _payment_label(bucket),
                "paid": bucket in {"paid", "no_amount"},
                "late": late,
                "delivered": delivered,
            }
        )
    deliveries.sort(key=lambda row: (row["time"] is None, row["time"] or "", row["reference"]))
    bake_map: dict[str, int] = {}
    for order in orders:
        if order.status not in BAKE_STATUSES:
            continue
        for item in items_by_order.get(order.id, []):
            for name, qty in _bake_lines(
                item,
                products.get(item.product_id) if item.product_id else None,
                kit_breads,
            ):
                bake_map[name] = bake_map.get(name, 0) + qty
    bake = [{"name": name, "qty": qty} for name, qty in sorted(bake_map.items())]
    return {
        "day": day,
        "date": target.isoformat(),
        "date_label": agenda_date_label(target),
        "bread_units": sum(row["qty"] for row in bake),
        "bake": bake,
        "deliveries": deliveries,
        "pending": _pending(session, target, orders, payments, excluded),
    }


def set_order_time(session: Session, order_id: UUID, raw_time: str, *, actor_ref: str) -> Order:
    order = session.get(Order, order_id)
    if order is None:
        raise NotFoundError("pedido não encontrado")
    if order.status in {OrderStatus.CANCELLED.value, OrderStatus.COMPLETED.value}:
        raise ConflictError("este pedido não aceita mudança de horário")
    parsed = parse_preferred_time(raw_time)
    if parsed is None:
        raise ConfirmationError("informe o horário como 16:30")
    clock = format_preferred_time(parsed)
    order.preferred_time = parsed
    _append_history(session, order, order.status, f"horário combinado: {clock}", actor_ref)
    session.flush()
    return order


def enqueue_due_reminders(session: Session, settings: Settings, now: datetime) -> int:
    local = now.astimezone(bakery_now(settings).tzinfo) if now.tzinfo else bakery_now(settings)
    if now.tzinfo is not None:
        from app.domain.bakery_time import bakery_zone

        local = now.astimezone(bakery_zone(settings))
    prefs = get_reminder_settings(session)
    created = 0
    today = local.date()
    tomorrow = today + timedelta(days=1)
    clock = f"{local.hour:02d}:{local.minute:02d}"
    if prefs["evening_enabled"] and clock >= prefs["evening_time"]:
        board = today_board(session, settings, "tomorrow", now=local)
        unpaid = sum(1 for row in board["pending"] if row["kind"] == "unpaid")
        missing_address = sum(1 for row in board["pending"] if row["kind"] == "no_address")
        created += enqueue_event_pushes(
            session,
            settings,
            event_key=f"day_before_summary:{tomorrow.isoformat()}",
            kind="day_before_summary",
            order_id=None,
            date_request_id=None,
            title=f"Amanhã: {board['bread_units']} pães, {len(board['deliveries'])} entregas",
            body=f"Resolver hoje: {unpaid} sem pagamento, {missing_address} sem endereço",
            path="/admin",
        )
    if prefs["morning_enabled"] and clock >= prefs["morning_time"]:
        board = today_board(session, settings, "today", now=local)
        bits = []
        for row in board["deliveries"]:
            if row["time"]:
                hour = str(int(row["time"][:2]))
                bits.append(f"{hour}h {row['reference']}")
        created += enqueue_event_pushes(
            session,
            settings,
            event_key=f"morning_summary:{today.isoformat()}",
            kind="morning_summary",
            order_id=None,
            date_request_id=None,
            title=f"Hoje: {len(board['deliveries'])} entregas",
            body=" · ".join(bits) or "Nenhuma entrega com horário.",
            path="/admin",
        )
    board_today = today_board(session, settings, "today", now=local)
    for row in board_today["deliveries"]:
        if not row["time"] or row["delivered"]:
            continue
        due = datetime.combine(today, time.fromisoformat(row["time"]), tzinfo=local.tzinfo)
        hour_label = f"{int(row['time'][:2])}h"
        if prefs["before_enabled"]:
            start = due - timedelta(minutes=int(prefs["before_minutes"]))
            if start <= local < due:
                created += enqueue_event_pushes(
                    session,
                    settings,
                    event_key=f"delivery_soon:{row['order_id']}:{today.isoformat()}",
                    kind="delivery_soon",
                    order_id=UUID(row["order_id"]),
                    date_request_id=None,
                    title=f"{hour_label} · entrega {row['reference']}",
                    body=f"{hour_label} · entrega {row['reference']}",
                    path=row["href"],
                )
        if prefs["late_enabled"] and local >= due + timedelta(minutes=15):
            created += enqueue_event_pushes(
                session,
                settings,
                event_key=f"delivery_late:{row['order_id']}:{today.isoformat()}",
                kind="delivery_late",
                order_id=UUID(row["order_id"]),
                date_request_id=None,
                title=f"Entrega das {hour_label} não marcada · {row['reference']}",
                body=f"Entrega das {hour_label} não marcada · {row['reference']}",
                path=row["href"],
            )
    return created


def _clock(value: object, fallback: str) -> str:
    text = str(value or fallback).strip()
    parsed = parse_preferred_time(text)
    if parsed is None:
        raise ConfirmationError("informe o horário como 16:30")
    return format_preferred_time(parsed) or fallback


def _time_passed(clock: str, moment: datetime) -> bool:
    current = f"{moment.hour:02d}:{moment.minute:02d}"
    return current > clock


def _items_for(session: Session, order_ids: list[UUID]) -> dict[UUID, list[OrderItem]]:
    found: dict[UUID, list[OrderItem]] = {order_id: [] for order_id in order_ids}
    if not order_ids:
        return found
    for item in session.scalars(select(OrderItem).where(OrderItem.order_id.in_(order_ids))):
        found.setdefault(item.order_id, []).append(item)
    return found


def _payments_for(session: Session, order_ids: list[UUID]) -> dict[UUID, list[PaymentRecord]]:
    found: dict[UUID, list[PaymentRecord]] = {order_id: [] for order_id in order_ids}
    if not order_ids:
        return found
    for row in session.scalars(select(PaymentRecord).where(PaymentRecord.order_id.in_(order_ids))):
        found.setdefault(row.order_id, []).append(row)
    return found


def _products_for(session: Session, items_by_order: dict[UUID, list[OrderItem]]) -> dict[UUID, Product]:
    ids = {item.product_id for rows in items_by_order.values() for item in rows if item.product_id}
    if not ids:
        return {}
    return {row.id: row for row in session.scalars(select(Product).where(Product.id.in_(ids)))}


def _summary(
    items: list[OrderItem],
    products: dict[UUID, Product],
    kit_breads: list[Product],
) -> str:
    parts = []
    for item in items:
        product = products.get(item.product_id) if item.product_id else None
        label = item.shape_name_snapshot or item.dough_name_snapshot or "pão"
        if product is not None and product.kind == "kit":
            flavors = _resolved_kit_flavors(item.shape_name_snapshot, kit_breads)
            if flavors:
                left = (item.shape_name_snapshot or "").split(" · ", 1)[0]
                label = f"{left} · {' + '.join(flavors)}" if left else " + ".join(flavors)
        parts.append(f"{item.quantity}× {label}")
    return " · ".join(parts) or "pão"


def _payment_label(bucket: str) -> str:
    return {
        "paid": "pago",
        "awaiting": "aguardando pagamento",
        "processing": "pagamento em processamento",
        "no_charge": "sem cobrança",
        "no_amount": "sem valor",
        "failed": "pagamento com falha",
        "refunded": "estornado",
        "partial_refund": "estorno parcial",
        "charge_cancelled": "cobrança cancelada",
    }.get(bucket, "pagamento a conferir")


def _kit_flavors(snapshot: str | None) -> list[str]:
    text = snapshot or ""
    if " · " not in text:
        return []
    right = text.split(" · ", 1)[1]
    return [part.strip() for part in right.split(" + ") if part.strip()]


def _kit_breads(session: Session) -> list[Product]:
    return list(
        session.scalars(
            select(Product).where(Product.kind == "bread", Product.kit_eligible.is_(True))
        )
    )


def _resolve_flavor(piece: str, kit_breads: list[Product]) -> str:
    matches = [row for row in kit_breads if row.name.startswith(piece)]
    if not matches:
        return piece
    matches.sort(key=lambda row: (len(row.name), row.name))
    return matches[0].name


def _resolved_kit_flavors(snapshot: str | None, kit_breads: list[Product]) -> list[str]:
    return [_resolve_flavor(piece, kit_breads) for piece in _kit_flavors(snapshot)]


def _kit_bake_name(flavor: str) -> str:
    return f"{flavor} · 250 g (kit)"


def _bake_lines(
    item: OrderItem, product: Product | None, kit_breads: list[Product]
) -> list[tuple[str, int]]:
    if product is not None and product.kind == "kit":
        flavors = _resolved_kit_flavors(item.shape_name_snapshot, kit_breads)
        if flavors:
            counts: dict[str, int] = {}
            for flavor in flavors:
                counts[flavor] = counts.get(flavor, 0) + item.quantity
            return [(_kit_bake_name(name), qty) for name, qty in counts.items()]
        units = item.physical_units or item.quantity
        return [(item.dough_name_snapshot or "Kit", units)]
    name = item.dough_name_snapshot or item.shape_name_snapshot or "Pão"
    variant = item.shape_name_snapshot or ""
    if variant and variant not in name:
        name = f"{name} {variant}".strip()
    qty = item.physical_units or item.quantity
    return [(name, qty)]


def _pending(
    session: Session,
    target: date,
    orders: list[Order],
    payments: dict[UUID, list[PaymentRecord]],
    excluded: set[UUID],
) -> list[dict]:
    pending: list[dict] = []
    unanswered = list(
        session.scalars(select(DateRequest).where(DateRequest.status == "pending"))
    )
    if unanswered:
        pending.append(
            {
                "kind": "unanswered",
                "label": (
                    "1 solicitação sem resposta"
                    if len(unanswered) == 1
                    else f"{len(unanswered)} solicitações sem resposta"
                ),
                "href": "/admin/pedidos?lens=solicitacoes",
            }
        )
    for order in orders:
        if order.id in excluded:
            continue
        bucket = classify_payment(order, payments.get(order.id, []))
        short = customer_short_name(order.customer_name)
        href = f"/admin/pedidos/{order.id}"
        if order.status in UNPAID_STATUSES and bucket not in {"paid", "no_amount"}:
            pending.append(
                {
                    "kind": "unpaid",
                    "label": f"{short} · aceito, ainda sem pagamento",
                    "href": href,
                }
            )
        if order_delivery_pending(order):
            pending.append(
                {
                    "kind": "no_address",
                    "label": f"{short} · entrega sem endereço",
                    "href": href,
                }
            )
        if order.preferred_time is None and order.status != OrderStatus.COMPLETED.value:
            pending.append(
                {
                    "kind": "no_time",
                    "label": f"{short} · pedido sem horário",
                    "href": href,
                }
            )
    return pending
