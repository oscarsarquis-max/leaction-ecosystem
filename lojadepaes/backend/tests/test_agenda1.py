"""AGENDA1: Hoje e amanhã, horário combinado e avisos do celular."""

from datetime import datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from app.core.config import get_settings
from app.domain.bakery_time import bakery_zone
from app.domain.schedule import ensure_schedule_settings
from app.domain.today_ops import enqueue_due_reminders, today_board
from app.domain.web_push import save_subscription
from app.models.date_requests import DateRequest
from app.models.email_outbox import EmailOutbox
from app.models.enums import EditorialStatus
from app.models.managerial import OpsPushDelivery
from app.models.orders import Order, OrderItem, OrderStatusHistory
from app.models.payments import PaymentRecord
from app.models.products import Product, ProductVariant
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from tests.admin_client import admin_client, login

assert admin_client

ZONE = ZoneInfo("America/Sao_Paulo")
_P256 = "B" * 80
_AUTH = "C" * 24


def _headers(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": login(client)}


def _order(
    db: Session,
    *,
    day,
    status: str,
    clock: time | None,
    name: str,
    modality: str = "pickup",
    delivered: bool = False,
) -> Order:
    order = Order(
        public_reference=f"LP{uuid4().hex[:10].upper()}",
        status=status,
        fulfillment_modality=modality,
        preferred_time=clock,
        customer_name=name,
        customer_email=f"{uuid4().hex[:8]}@lojadepaes.com.br",
        customer_note="",
        currency="BRL",
        total_cents=4000,
        production_local_date=day,
        delivery_confirmed_at=datetime(day.year, day.month, day.day, 12, tzinfo=ZONE) if delivered else None,
    )
    db.add(order)
    db.flush()
    return order


def _item(db: Session, order: Order, product: Product, variant: ProductVariant, *, snapshot: str, qty: int = 1) -> None:
    db.add(
        OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_variant_id=variant.id,
            dough_name_snapshot=product.name,
            shape_name_snapshot=snapshot,
            quantity=qty,
            physical_units=qty * (variant.physical_units or 1),
            unit_price_cents=variant.price_cents,
            line_total_cents=(variant.price_cents or 0) * qty,
        )
    )
    db.flush()


def _kit_pair(db: Session) -> tuple[Product, ProductVariant]:
    product = Product(
        name="Kit Natal",
        slug=f"kit-{uuid4().hex[:8]}",
        short_description="dois",
        featured_image_alt="caixa",
        editorial_status=EditorialStatus.PUBLISHED.value,
        is_available=True,
        kind="kit",
        kit_eligible=False,
    )
    db.add(product)
    db.flush()
    variant = ProductVariant(
        product_id=product.id,
        display_name="2 pães de 250 g",
        presentation_type="pack",
        units_per_pack=2,
        physical_units=2,
        price_cents=6500,
        currency="BRL",
        is_active=True,
    )
    db.add(variant)
    db.flush()
    return product, variant


def _pay(db: Session, order: Order) -> None:
    db.add(
        PaymentRecord(
            order_id=order.id,
            provider="actionhub",
            expected_cents=order.total_cents or 0,
            currency="BRL",
            financial_status="paid",
            amount_paid_cents=order.total_cents or 0,
        )
    )
    db.flush()


def test_kit_flavors_sum_into_bake(db: Session) -> None:
    settings = get_settings()
    day = datetime.now(ZONE).date()
    kit, variant = _kit_pair(db)
    first = _order(db, day=day, status="confirmed", clock=time(9, 0), name="Ana Silva")
    second = _order(db, day=day, status="in_production", clock=time(10, 0), name="Bruno Tavares")
    snapshot = "2 pães de 250 g · Canela + Café"
    _item(db, first, kit, variant, snapshot=snapshot, qty=2)
    _item(db, second, kit, variant, snapshot=snapshot, qty=1)
    db.commit()
    board = today_board(db, settings, "today")
    names = {row["name"]: row["qty"] for row in board["bake"]}
    assert names["Canela · 250 g (kit)"] == 3
    assert names["Café · 250 g (kit)"] == 3
    assert board["bread_units"] == 6


def _bread(db: Session, name: str) -> Product:
    product = Product(
        name=name,
        slug=f"pao-{uuid4().hex[:8]}",
        short_description="sabor",
        featured_image_alt="pão",
        editorial_status=EditorialStatus.PUBLISHED.value,
        is_available=True,
        kind="bread",
        kit_eligible=True,
    )
    db.add(product)
    db.flush()
    return product


def test_truncated_kit_snapshot_resolves_full_flavor_name(db: Session) -> None:
    settings = get_settings()
    day = datetime.now(ZONE).date()
    kit, variant = _kit_pair(db)
    lemon = "Pão de Limão Sicicilano (Lemon Bread)"
    rolled = "Rolled Bread de Pepperoni com Muçarela e Manteiga de Alho"
    _bread(db, lemon)
    _bread(db, rolled)
    order = _order(db, day=day, status="confirmed", clock=time(9, 0), name="Ana Silva")
    snapshot = "Pacote com 2 unidades · Pão de Limão Sicicilano (Lemon Bread) + Rolled Bread de Pepperoni com Muçarela e Manteiga de Alh"
    _item(db, order, kit, variant, snapshot=snapshot, qty=2)
    db.commit()
    board = today_board(db, settings, "today")
    names = {row["name"]: row["qty"] for row in board["bake"]}
    assert names[f"{lemon} · 250 g (kit)"] == 2
    assert names[f"{rolled} · 250 g (kit)"] == 2
    assert board["deliveries"][0]["summary"] == f"2× Pacote com 2 unidades · {lemon} + {rolled}"


def test_flavor_without_pao_keeps_catalog_name(db: Session) -> None:
    settings = get_settings()
    day = datetime.now(ZONE).date()
    kit, variant = _kit_pair(db)
    rolled = "Rolled Bread de Alho"
    _bread(db, rolled)
    order = _order(db, day=day, status="confirmed", clock=time(11, 0), name="Bruno Tavares")
    _item(db, order, kit, variant, snapshot=f"Pacote com 2 unidades · {rolled} + {rolled}", qty=1)
    db.commit()
    names = {row["name"]: row["qty"] for row in today_board(db, settings, "today")["bake"]}
    assert names[f"{rolled} · 250 g (kit)"] == 2
    assert all(not name.startswith("Pão de Rolled") for name in names)


def test_deliveries_sort_by_time_with_blank_last(db: Session) -> None:
    settings = get_settings()
    day = datetime.now(ZONE).date()
    late = _order(db, day=day, status="ready", clock=time(18, 0), name="Rui Pires")
    early = _order(db, day=day, status="confirmed", clock=time(9, 0), name="Ana Silva")
    blank = _order(db, day=day, status="confirmed", clock=None, name="Lia Costa")
    db.commit()
    refs = [row["reference"] for row in today_board(db, settings, "today")["deliveries"]]
    assert refs == [early.public_reference, late.public_reference, blank.public_reference]


def test_late_is_today_past_time_and_not_delivered(db: Session) -> None:
    settings = get_settings()
    now = datetime.now(ZONE).replace(hour=15, minute=0, second=0, microsecond=0)
    day = now.date()
    overdue = _order(db, day=day, status="ready", clock=time(14, 0), name="Carla Mendes")
    future = _order(db, day=day, status="ready", clock=time(18, 0), name="Rui Pires")
    done = _order(db, day=day, status="ready", clock=time(10, 0), name="Lia Costa", delivered=True)
    db.commit()
    rows = {row["reference"]: row for row in today_board(db, settings, "today", now=now)["deliveries"]}
    assert rows[overdue.public_reference]["late"] is True
    assert rows[future.public_reference]["late"] is False
    assert rows[done.public_reference]["late"] is False


def test_pending_lists_unanswered_unpaid_address_and_time(db: Session, admin_client: TestClient) -> None:
    del admin_client
    settings = get_settings()
    day = datetime.now(ZONE).date()
    unpaid = _order(db, day=day, status="confirmed", clock=time(11, 0), name="Bruno Tavares")
    missing = _order(
        db, day=day, status="confirmed", clock=time(12, 0), name="Dora Lima", modality="delivery"
    )
    _pay(db, missing)
    silent = _order(db, day=day, status="confirmed", clock=None, name="Eva Nunes")
    _pay(db, silent)
    db.add(
        DateRequest(
            status="pending",
            desired_date=day,
            customer_name="Solicitante",
            customer_email="solicitante@lojadepaes.com.br",
            message="dois pães",
            idempotency_key=f"agenda-{uuid4().hex[:8]}",
            client_host="127.0.0.1",
        )
    )
    db.commit()
    kinds = {row["kind"] for row in today_board(db, settings, "today")["pending"]}
    assert {"unanswered", "unpaid", "no_address", "no_time"} <= kinds
    unpaid_row = next(row for row in today_board(db, settings, "today")["pending"] if row["href"].endswith(str(unpaid.id)))
    assert unpaid_row["kind"] == "unpaid"


def test_patch_time_records_history_and_rejects_closed(admin_client: TestClient, db: Session) -> None:
    day = datetime.now(ZONE).date()
    open_order = _order(db, day=day, status="confirmed", clock=None, name="Ana Silva")
    closed = _order(db, day=day, status="completed", clock=time(9, 0), name="Rui Pires")
    db.commit()
    headers = _headers(admin_client)
    saved = admin_client.patch(
        f"/api/v1/admin/orders/{open_order.id}/time",
        headers=headers,
        json={"time": "16:30"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["preferred_time"].startswith("16:30")
    reason = db.scalar(
        select(OrderStatusHistory.reason).where(OrderStatusHistory.order_id == open_order.id)
    )
    assert reason == "horário combinado: 16:30"
    mails = db.scalar(select(func.count()).select_from(EmailOutbox).where(EmailOutbox.order_id == open_order.id))
    assert int(mails or 0) == 0
    blocked = admin_client.patch(
        f"/api/v1/admin/orders/{closed.id}/time",
        headers=headers,
        json={"time": "10:00"},
    )
    assert blocked.status_code == 409


def test_reminder_settings_defaults_and_validation(admin_client: TestClient, db: Session) -> None:
    ensure_schedule_settings(db)
    db.commit()
    headers = _headers(admin_client)
    current = admin_client.get("/api/v1/admin/ops/reminders", headers=headers)
    assert current.status_code == 200, current.text
    assert current.json()["evening_time"] == "20:00"
    assert current.json()["before_minutes"] == 60
    saved = admin_client.put(
        "/api/v1/admin/ops/reminders",
        headers=headers,
        json={
            "evening_enabled": False,
            "evening_time": "19:30",
            "morning_enabled": True,
            "morning_time": "07:00",
            "before_enabled": True,
            "before_minutes": 45,
            "late_enabled": True,
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["evening_enabled"] is False
    assert saved.json()["before_minutes"] == 45
    invalid = admin_client.put(
        "/api/v1/admin/ops/reminders",
        headers=headers,
        json={
            "evening_enabled": True,
            "evening_time": "20:00",
            "morning_enabled": True,
            "morning_time": "06:00",
            "before_enabled": True,
            "before_minutes": 5,
            "late_enabled": True,
        },
    )
    assert invalid.status_code == 422


def test_four_reminders_are_idempotent(
    db: Session, admin_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    del admin_client
    monkeypatch.setattr("app.domain.web_push.vapid_configured", lambda settings: True)
    get_settings.cache_clear()
    settings = get_settings()
    day = datetime.now(ZONE).date()
    soon = _order(db, day=day, status="confirmed", clock=time(11, 0), name="Ana Silva")
    late = _order(db, day=day, status="confirmed", clock=time(9, 0), name="Rui Pires")
    _pay(db, soon)
    _pay(db, late)
    order = soon
    save_subscription(
        db,
        settings,
        actor_ref="admin:padaria",
        endpoint=f"https://fcm.googleapis.com/fcm/send/{uuid4().hex}",
        p256dh=_P256,
        auth_secret=_AUTH,
        label="Este aparelho",
    )
    prefs = ensure_schedule_settings(db)
    prefs.reminder_evening_enabled = True
    prefs.reminder_evening_time = "06:00"
    prefs.reminder_morning_enabled = True
    prefs.reminder_morning_time = "06:00"
    prefs.reminder_before_enabled = True
    prefs.reminder_before_minutes = 60
    prefs.reminder_late_enabled = True
    db.commit()
    moment = datetime(day.year, day.month, day.day, 10, 30, tzinfo=bakery_zone(settings))
    first = enqueue_due_reminders(db, settings, moment)
    second = enqueue_due_reminders(db, settings, moment)
    kinds = set(db.scalars(select(OpsPushDelivery.kind)))
    assert first == 4
    assert second == 0
    assert kinds == {"day_before_summary", "morning_summary", "delivery_soon", "delivery_late"}
    bodies = " ".join(db.scalars(select(OpsPushDelivery.body)))
    assert "Ana" not in bodies
    assert order.public_reference in bodies


def test_disabled_reminder_does_not_enqueue(
    db: Session, admin_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    del admin_client
    monkeypatch.setattr("app.domain.web_push.vapid_configured", lambda settings: True)
    get_settings.cache_clear()
    settings = get_settings()
    day = datetime.now(ZONE).date()
    order = _order(db, day=day, status="confirmed", clock=time(10, 0), name="Ana Silva")
    _pay(db, order)
    save_subscription(
        db,
        settings,
        actor_ref="admin:padaria",
        endpoint=f"https://fcm.googleapis.com/fcm/send/{uuid4().hex}",
        p256dh=_P256,
        auth_secret=_AUTH,
        label="Este aparelho",
    )
    prefs = ensure_schedule_settings(db)
    prefs.reminder_evening_enabled = False
    prefs.reminder_morning_enabled = False
    prefs.reminder_before_enabled = False
    prefs.reminder_late_enabled = False
    db.commit()
    moment = datetime(day.year, day.month, day.day, 20, 30, tzinfo=bakery_zone(settings))
    assert enqueue_due_reminders(db, settings, moment) == 0
    assert db.scalar(select(func.count()).select_from(OpsPushDelivery)) == 0
