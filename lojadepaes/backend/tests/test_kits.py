"""KIT1: kit promocional fora da vitrine e escolha de sabores no pedido."""

from collections.abc import Iterator
from datetime import timedelta
from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.db.session import reset_engine
from app.domain.bakery_time import bakery_today
from app.domain.kits import KIT_CHOICE_MESSAGE
from app.main import create_app
from app.models.enums import EditorialStatus
from app.models.orders import OrderItem
from app.models.products import Product, ProductVariant
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.admin_client import TEST_ADMIN_HASH, TEST_ADMIN_USER, TEST_SESSION_SECRET, login
from tests.db_fixtures import NEW_ORDER_ADDRESS
from tests.test_admin_products import _auth, _create_ready, _image_bytes


@pytest.fixture
def product_client(db: Session, tmp_path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    del db
    monkeypatch.setenv("LOJADEPAES_ADMIN_USERNAME", TEST_ADMIN_USER)
    monkeypatch.setenv("LOJADEPAES_ADMIN_PASSWORD_HASH", TEST_ADMIN_HASH)
    monkeypatch.setenv("LOJADEPAES_ADMIN_SESSION_SECRET", TEST_SESSION_SECRET)
    monkeypatch.setenv("LOJADEPAES_MEDIA_DIR", str(tmp_path))
    get_settings.cache_clear()
    reset_engine()
    with TestClient(create_app()) as client:
        yield client
    get_settings.cache_clear()
    reset_engine()


@pytest.fixture
def shop_client(db: Session, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    del db
    monkeypatch.setenv("LOJADEPAES_ACTIONHUB_APP_SECRET", "loja-test-secret")
    get_settings.cache_clear()
    reset_engine()
    with TestClient(create_app()) as client:
        yield client
    get_settings.cache_clear()
    reset_engine()


def _bread(db: Session, name: str, *, eligible: bool = True) -> Product:
    product = Product(
        name=name,
        slug=f"sabor-{uuid4().hex[:8]}",
        short_description="pão da vitrine",
        featured_image_alt="pão",
        editorial_status=EditorialStatus.PUBLISHED.value,
        is_available=True,
        kind="bread",
        kit_eligible=eligible,
    )
    db.add(product)
    db.flush()
    db.add(
        ProductVariant(
            product_id=product.id,
            display_name="250 g",
            presentation_type="weight",
            net_weight_grams=250,
            physical_units=1,
            price_cents=1800,
            currency="BRL",
            is_active=True,
        )
    )
    db.flush()
    return product


def _kit(db: Session) -> tuple[Product, ProductVariant]:
    product = Product(
        name="Kit de Natal",
        slug=f"kit-{uuid4().hex[:8]}",
        short_description="Dois pães à escolha.",
        featured_image_alt="caixa",
        editorial_status=EditorialStatus.PUBLISHED.value,
        is_available=True,
        kind="kit",
        promo_theme="natal",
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
    return product, variant


def _future() -> str:
    return (bakery_today(get_settings()) + timedelta(days=21)).isoformat()


def _bake_day() -> str:
    today = bakery_today(get_settings())
    delta = (3 - today.isoweekday()) % 7
    day = today + timedelta(days=delta)
    if day <= today:
        day += timedelta(days=7)
    return day.isoformat()


def test_catalog_kits_skip_focaccia_and_the_kit(shop_client: TestClient, db: Session) -> None:
    lemon = _bread(db, "Pão de Limão")
    focaccia = _bread(db, "Focaccia de Alecrim", eligible=False)
    kit, variant = _kit(db)
    db.commit()
    listed = shop_client.get("/api/v1/catalog/products")
    assert listed.status_code == 200
    slugs = {item["slug"] for item in listed.json()["items"]}
    assert kit.slug not in slugs
    showcase = shop_client.get("/api/v1/catalog/showcase")
    assert kit.slug not in {item["slug"] for item in showcase.json()["items"]}
    kits = shop_client.get("/api/v1/catalog/kits")
    assert kits.status_code == 200, kits.text
    body = kits.json()
    found = next(item for item in body["items"] if item["slug"] == kit.slug)
    assert found["kind"] == "kit"
    assert found["promo_theme"] == "natal"
    assert all(item["kind"] == "kit" for item in body["items"])
    flavor_slugs = {item["slug"] for item in body["flavors"]}
    assert lemon.slug in flavor_slugs
    assert focaccia.slug not in flavor_slugs
    assert kit.slug not in flavor_slugs
    detail = shop_client.get(f"/api/v1/catalog/products/{kit.slug}")
    assert detail.status_code == 200
    assert detail.json()["kind"] == "kit"


def test_quote_kit_records_flavors_and_physical_units(shop_client: TestClient, db: Session) -> None:
    lemon = _bread(db, "Pão de Limão")
    sovado = _bread(db, "Pão Sovado")
    _kit_product, variant = _kit(db)
    db.commit()
    quote = shop_client.post(
        "/api/v1/storefront/quote",
        json={
            "requested_date": _bake_day(),
            "items": [
                {
                    "variant_id": str(variant.id),
                    "quantity": 1,
                    "kit_choices": [lemon.slug, sovado.slug],
                }
            ],
        },
    )
    assert quote.status_code == 200, quote.text
    item = quote.json()["items"][0]
    assert item["variant_name"] == "2 pães de 250 g · Pão de Limão + Pão Sovado"
    assert item["physical_units"] == 2
    submitted = shop_client.post(
        "/api/v1/storefront/orders",
        json={
            "requested_date": _bake_day(),
            "items": [
                {
                    "variant_id": str(variant.id),
                    "quantity": 1,
                    "kit_choices": [lemon.slug, sovado.slug],
                }
            ],
            "quoted_cents": 4000,
            "customer_name": "Ana",
            "customer_email": "ana@lojadepaes.com.br",
            "idempotency_key": f"kit-{uuid4().hex}",
            **NEW_ORDER_ADDRESS,
        },
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["items"][0]["variant_name"] == item["variant_name"]


def test_kit_choices_are_rejected_when_invalid(shop_client: TestClient, db: Session) -> None:
    lemon = _bread(db, "Pão de Limão")
    focaccia = _bread(db, "Focaccia de Alecrim", eligible=False)
    plain = _bread(db, "Pão de Mel")
    plain_variant = db.scalar(select(ProductVariant).where(ProductVariant.product_id == plain.id))
    _kit_product, variant = _kit(db)
    db.commit()
    day = _bake_day()

    def quote(choices, variant_id=str(variant.id)):
        return shop_client.post(
            "/api/v1/storefront/quote",
            json={
                "requested_date": day,
                "items": [{"variant_id": variant_id, "quantity": 1, "kit_choices": choices}],
            },
        )

    short = quote([lemon.slug])
    assert short.status_code == 422
    assert short.json()["detail"] == KIT_CHOICE_MESSAGE
    blocked = quote([lemon.slug, focaccia.slug])
    assert blocked.status_code == 422
    assert blocked.json()["detail"] == KIT_CHOICE_MESSAGE
    missing = quote([lemon.slug, "sabor-que-nao-existe"])
    assert missing.status_code == 422
    assert missing.json()["detail"] == KIT_CHOICE_MESSAGE
    bread = quote([lemon.slug], str(plain_variant.id))
    assert bread.status_code == 422
    assert bread.json()["detail"] != KIT_CHOICE_MESSAGE
    adapted = shop_client.post(
        "/api/v1/storefront/quote",
        json={
            "requested_date": day,
            "items": [
                {
                    "variant_id": str(variant.id),
                    "quantity": 1,
                    "kit_choices": [lemon.slug, lemon.slug],
                    "adaptation_text": "sem sal",
                    "adaptation_reason": "preference",
                }
            ],
        },
    )
    assert adapted.status_code == 422


def test_publish_kit_without_recipe_base(product_client: TestClient) -> None:
    headers = _auth(product_client)
    created = product_client.post(
        "/api/v1/admin/products",
        headers=headers,
        json={
            "name": "Kit de Natal",
            "kind": "kit",
            "promo_theme": "natal",
            "kit_eligible": False,
            "short_description": "Dois pães à escolha.",
            "featured_image_alt": "Caixa de Natal com dois pães",
            "ingredients": [],
            "variants": [
                {
                    "display_name": "2 pães de 250 g",
                    "presentation_type": "pack",
                    "units_per_pack": 2,
                    "price_text": "40,00",
                    "is_active": True,
                }
            ],
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["kind"] == "kit"
    assert body["promo_theme"] == "natal"
    assert body["kit_eligible"] is False
    assert body["recipe_base_id"] is None
    assert body["variants"][0]["physical_units"] == 2
    product_id = body["id"]
    uploaded = product_client.post(
        f"/api/v1/admin/products/{product_id}/image",
        headers=headers,
        files={"file": ("kit.png", _image_bytes(), "image/png")},
        data={"alt": "Caixa de Natal com dois pães"},
    )
    assert uploaded.status_code == 200, uploaded.text
    published = product_client.post(f"/api/v1/admin/products/{product_id}/publish", headers=headers)
    assert published.status_code == 200, published.text
    assert published.json()["editorial_status"] == "published"
    assert published.json()["showcase_position"] is None
    public = product_client.get("/api/v1/catalog/showcase").json()
    assert published.json()["slug"] not in {item["slug"] for item in public["items"]}
    listed = product_client.get("/api/v1/catalog/products").json()
    assert published.json()["slug"] not in {item["slug"] for item in listed["items"]}
    refused = product_client.put(
        "/api/v1/admin/showcase/slots/1",
        headers=headers,
        json={"product_id": product_id},
    )
    assert refused.status_code == 400


def test_date_request_with_kit(product_client: TestClient, db: Session) -> None:
    lemon = _bread(db, "Pão de Limão")
    sovado = _bread(db, "Pão Sovado")
    _kit_product, variant = _kit(db)
    db.commit()
    created = product_client.post(
        "/api/v1/schedule/date-requests",
        json={
            "desired_date": _future(),
            "customer_name": "Ana",
            "customer_email": "ana-kit@lojadepaes.com.br",
            "idempotency_key": f"kit-date-{uuid4().hex}",
            "lines": [
                {
                    "variant_id": str(variant.id),
                    "quantity": 1,
                    "kit_choices": [lemon.slug, sovado.slug],
                }
            ],
        },
    )
    assert created.status_code == 200, created.text
    headers = {"X-CSRF-Token": login(product_client)}
    detail = product_client.get(
        f"/api/v1/admin/date-requests/{created.json()['id']}", headers=headers
    )
    assert detail.status_code == 200, detail.text
    snapshot = detail.json()["cart_context"][0]
    assert snapshot["variant_name"] == "2 pães de 250 g · Pão de Limão + Pão Sovado"
    accepted = product_client.post(
        f"/api/v1/admin/date-requests/{created.json()['id']}",
        headers=headers,
        json={"action": "accept"},
    )
    assert accepted.status_code == 200, accepted.text
    item = db.scalar(select(OrderItem).where(OrderItem.product_variant_id == variant.id))
    assert item is not None
    assert item.shape_name_snapshot == snapshot["variant_name"]
    assert item.physical_units == 2


def test_published_bread_still_reaches_the_showcase(product_client: TestClient) -> None:
    headers = _auth(product_client)
    ready = _create_ready(product_client, headers)
    published = product_client.post(
        f"/api/v1/admin/products/{ready['id']}/publish", headers=headers
    )
    assert published.status_code == 200, published.text
    showcase = product_client.get("/api/v1/catalog/showcase").json()
    assert published.json()["slug"] in {item["slug"] for item in showcase["items"]}
