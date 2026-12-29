"""ACEITE1: o aceite do gestor passa por cima da agenda e registra a exceção."""

from datetime import timedelta
from uuid import uuid4

from app.core.config import get_settings
from app.domain.bakery_time import bakery_today
from app.domain.recipe_bases import create_recipe_base
from app.domain.schedule import ensure_schedule_settings, save_date_override
from app.domain.orders import confirm_order
from app.domain.storefront_orders import submit_order
from app.models.date_requests import DateRequest
from app.models.email_outbox import EmailOutbox
from app.models.enums import EditorialStatus
from app.models.orders import Order, OrderItem, OrderStatusHistory
from app.models.products import Product, ProductVariant
from app.models.schedule import ScheduleClosure
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from tests.admin_client import admin_client, login
from tests.db_fixtures import NEW_ORDER_ADDRESS
from tests.test_schedule import _next_iso

assert admin_client


def _headers(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": login(client)}


def _bread(db: Session, name: str, *, eligible: bool = True) -> ProductVariant:
    base = create_recipe_base(db, code=f"rb-{uuid4().hex[:6]}", name=f"Massa {name[:12]}")
    product = Product(
        name=name,
        slug=f"aceite-{uuid4().hex[:8]}",
        short_description="teste",
        recipe_base_id=base.id,
        featured_image_alt="pão",
        editorial_status=EditorialStatus.PUBLISHED.value,
        is_available=True,
        kind="bread",
        kit_eligible=eligible,
    )
    db.add(product)
    db.flush()
    variant = ProductVariant(
        product_id=product.id,
        display_name="250 g",
        presentation_type="weight",
        net_weight_grams=250,
        physical_units=1,
        price_cents=1800,
        currency="BRL",
        is_active=True,
    )
    db.add(variant)
    db.flush()
    return variant


def _kit(db: Session) -> ProductVariant:
    product = Product(
        name="Kit da casa",
        slug=f"kit-{uuid4().hex[:8]}",
        short_description="dois pães",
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
        price_cents=4000,
        currency="BRL",
        is_active=True,
    )
    db.add(variant)
    db.flush()
    return variant


def _request(client: TestClient, key: str, desired: str, variant: ProductVariant | None = None) -> dict:
    payload = {
        "desired_date": desired,
        "customer_name": "Cliente Aceite",
        "customer_email": f"{key}@lojadepaes.com.br",
        "intended_quantity": 1,
        "message": "encomenda de teste",
        "idempotency_key": key,
        "lines": [],
    }
    if variant is not None:
        payload["lines"] = [{"variant_id": str(variant.id), "quantity": 1}]
        payload["intended_quantity"] = 1
    created = client.post("/api/v1/schedule/date-requests", json=payload)
    assert created.status_code == 200, created.text
    return created.json()


def _accept(client: TestClient, request_id: str, variant: ProductVariant, **extra) -> object:
    body = {
        "action": "accept",
        "operator_override": True,
        "lines": [{"variant_id": str(variant.id), "quantity": 1}],
        **extra,
    }
    return client.post(
        f"/api/v1/admin/date-requests/{request_id}",
        headers=_headers(client),
        json=body,
    )


def _history_has_exception(db: Session, order_id) -> bool:
    rows = db.query(OrderStatusHistory).filter_by(order_id=order_id).all()
    return any("Aceite por exceção do gestor" in (row.reason or "") for row in rows)


def test_accept_closed_period(admin_client: TestClient, db: Session) -> None:
    variant = _bread(db, "Pão período")
    day = _next_iso(3)
    db.commit()
    created = _request(admin_client, "aceite-periodo", day.isoformat(), variant)
    db.add(
        ScheduleClosure(
            start_date=day,
            end_date=day,
            first_eligible_date=day + timedelta(days=1),
            pause_intake=False,
            internal_reason="recesso de teste",
            created_by="test",
            updated_by="test",
        )
    )
    db.commit()
    preview = admin_client.get(
        f"/api/v1/admin/date-requests/{created['id']}", headers=_headers(admin_client)
    ).json()["accept_preview"]
    assert preview["can_accept"] is True
    assert preview["gaps"] == []
    assert preview["warnings"]
    accepted = _accept(admin_client, created["id"], variant)
    assert accepted.status_code == 200, accepted.text
    order = db.query(Order).filter_by(source_date_request_id=created["id"]).one()
    assert order.status == "confirmed"
    assert _history_has_exception(db, order.id)


def test_accept_day_without_production(admin_client: TestClient, db: Session) -> None:
    variant = _bread(db, "Pão fechado")
    day = _next_iso(1)
    db.commit()
    created = _request(admin_client, "aceite-fechado", day.isoformat(), variant)
    preview = admin_client.get(
        f"/api/v1/admin/date-requests/{created['id']}", headers=_headers(admin_client)
    ).json()["accept_preview"]
    assert preview["can_accept"] is True
    assert any("não tem produção" in item for item in preview["warnings"])
    accepted = _accept(admin_client, created["id"], variant)
    assert accepted.status_code == 200, accepted.text
    order = db.query(Order).filter_by(source_date_request_id=created["id"]).one()
    assert _history_has_exception(db, order.id)


def test_accept_full_oven(admin_client: TestClient, db: Session) -> None:
    variant = _bread(db, "Pão fornada")
    day = _next_iso(3)
    save_date_override(
        db,
        get_settings(),
        day,
        open_state="open",
        daily_physical_limit=1,
        daily_base_limit=None,
        eligibility_mode="inherit",
        eligible_base_ids=None,
    )
    filled, _token = submit_order(
        db,
        get_settings(),
        {
            "requested_date": day.isoformat(),
            "items": [{"variant_id": str(variant.id), "quantity": 1}],
            "quoted_cents": 1800,
            "customer_name": "Outra",
            "customer_email": "outra@lojadepaes.com.br",
            "idempotency_key": f"full-{uuid4().hex[:8]}",
            **NEW_ORDER_ADDRESS,
        },
    )
    confirm_order(db, filled.id, actor_ref="test:aceite1")
    db.commit()
    created = _request(admin_client, "aceite-cheia", day.isoformat(), variant)
    accepted = _accept(admin_client, created["id"], variant)
    assert accepted.status_code == 200, accepted.text
    order = db.query(Order).filter_by(source_date_request_id=created["id"]).one()
    history = db.query(OrderStatusHistory).filter_by(order_id=order.id).all()
    assert any("fornada já está completa" in (row.reason or "") for row in history)


def test_accept_past_date(admin_client: TestClient, db: Session) -> None:
    variant = _bread(db, "Pão passado")
    day = _next_iso(3)
    db.commit()
    created = _request(admin_client, "aceite-passado", day.isoformat(), variant)
    row = db.get(DateRequest, created["id"])
    assert row is not None
    row.desired_date = bakery_today(get_settings()) - timedelta(days=1)
    db.commit()
    preview = admin_client.get(
        f"/api/v1/admin/date-requests/{created['id']}", headers=_headers(admin_client)
    ).json()["accept_preview"]
    assert preview["can_accept"] is True
    assert any("já passou" in item for item in preview["warnings"])
    accepted = _accept(admin_client, created["id"], variant)
    assert accepted.status_code == 200, accepted.text
    order = db.query(Order).filter_by(source_date_request_id=created["id"]).one()
    assert _history_has_exception(db, order.id)


def test_accept_occupancy_off(admin_client: TestClient, db: Session) -> None:
    variant = _bread(db, "Pão ocupação")
    day = _next_iso(3)
    settings_row = ensure_schedule_settings(db)
    settings_row.occupancy_enabled = False
    db.commit()
    created = _request(admin_client, "aceite-ocupacao", day.isoformat(), variant)
    accepted = _accept(admin_client, created["id"], variant)
    assert accepted.status_code == 200, accepted.text
    order = db.query(Order).filter_by(source_date_request_id=created["id"]).one()
    assert order.status == "confirmed"
    assert order.holds_capacity is False
    assert _history_has_exception(db, order.id)


def test_accept_existing_order_with_operator_override(admin_client: TestClient, db: Session) -> None:
    variant = _bread(db, "Pão existente")
    day = _next_iso(3)
    submit_order(
        db,
        get_settings(),
        {
            "requested_date": day.isoformat(),
            "items": [{"variant_id": str(variant.id), "quantity": 1}],
            "quoted_cents": 1800,
            "customer_name": "Cliente Aceite",
            "customer_email": "aceite-existente@lojadepaes.com.br",
            "idempotency_key": f"exist-{uuid4().hex[:8]}",
            **NEW_ORDER_ADDRESS,
        },
    )
    db.commit()
    created = _request(admin_client, "aceite-existente", day.isoformat(), variant)
    blocked = admin_client.post(
        f"/api/v1/admin/date-requests/{created['id']}",
        headers=_headers(admin_client),
        json={"action": "accept", "lines": [{"variant_id": str(variant.id), "quantity": 1}]},
    )
    assert blocked.status_code == 409
    accepted = _accept(admin_client, created["id"], variant)
    assert accepted.status_code == 200, accepted.text
    assert db.query(Order).filter_by(source_date_request_id=created["id"]).count() == 1


def test_accept_kit_with_two_flavors(admin_client: TestClient, db: Session) -> None:
    canela = _bread(db, "Canela")
    cafe = _bread(db, "Café")
    kit = _kit(db)
    day = _next_iso(3)
    db.commit()
    created = _request(admin_client, "aceite-kit", day.isoformat())
    preview = admin_client.get(
        f"/api/v1/admin/date-requests/{created['id']}", headers=_headers(admin_client)
    ).json()["accept_preview"]
    assert preview["can_accept"] is False
    kit_choice = next(row for row in preview["catalog_choices"] if row["variant_id"] == str(kit.id))
    assert kit_choice["kit_units"] == 2
    slugs = {row["slug"] for row in preview["kit_flavors"]}
    canela_product = db.get(Product, canela.product_id)
    cafe_product = db.get(Product, cafe.product_id)
    assert canela_product is not None and cafe_product is not None
    assert canela_product.slug in slugs
    assert cafe_product.slug in slugs
    accepted = admin_client.post(
        f"/api/v1/admin/date-requests/{created['id']}",
        headers=_headers(admin_client),
        json={
            "action": "accept",
            "operator_override": True,
            "lines": [
                {
                    "variant_id": str(kit.id),
                    "quantity": 1,
                    "kit_choices": [canela_product.slug, cafe_product.slug],
                }
            ],
        },
    )
    assert accepted.status_code == 200, accepted.text
    order = db.query(Order).filter_by(source_date_request_id=created["id"]).one()
    item = db.query(OrderItem).filter_by(order_id=order.id).one()
    assert item.shape_name_snapshot == "2 pães de 250 g · Canela + Café"
    assert item.physical_units == 2


def test_close_silent_does_not_enqueue_email(admin_client: TestClient, db: Session) -> None:
    variant = _bread(db, "Pão silêncio")
    day = _next_iso(3)
    db.commit()
    created = _request(admin_client, "aceite-silencio", day.isoformat(), variant)
    closed = admin_client.post(
        f"/api/v1/admin/date-requests/{created['id']}",
        headers=_headers(admin_client),
        json={"action": "close_silent", "note": "erro no pedido; cliente refaz com o kit"},
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"
    mails = db.query(EmailOutbox).filter_by(date_request_id=created["id"]).all()
    assert all(row.kind != "date_request_declined" for row in mails)
