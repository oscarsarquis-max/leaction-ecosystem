"""VITRINE1: listagem com tipo do kit e exclusão fora da vitrine."""

from uuid import uuid4

from app.models.enums import EditorialStatus, ProductEventAction
from app.models.orders import Order, OrderItem
from app.models.products import Product, ProductEvent, ProductVariant, ShowcaseSlot
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.admin_client import admin_client, login

assert admin_client


def _headers(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": login(client)}


def _bread(db: Session, name: str, status: str = EditorialStatus.PUBLISHED.value) -> tuple[Product, ProductVariant]:
    product = Product(
        name=name,
        slug=f"pao-{uuid4().hex[:8]}",
        short_description="pão",
        featured_image_alt="pão",
        editorial_status=status,
        is_available=True,
        kind="bread",
        kit_eligible=True,
    )
    db.add(product)
    db.flush()
    variant = ProductVariant(
        product_id=product.id,
        display_name="500 g",
        presentation_type="weight",
        net_weight_grams=500,
        physical_units=1,
        price_cents=2490,
        currency="BRL",
        is_active=True,
    )
    db.add(variant)
    db.flush()
    return product, variant


def _order_item(db: Session, product: Product, variant: ProductVariant) -> None:
    order = Order(
        public_reference=f"LP{uuid4().hex[:10].upper()}",
        status="confirmed",
        customer_name="Cliente",
        customer_note="",
        currency="BRL",
    )
    db.add(order)
    db.flush()
    db.add(
        OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_variant_id=variant.id,
            quantity=1,
            unit_price_cents=variant.price_cents,
            line_total_cents=variant.price_cents,
        )
    )
    db.flush()


def test_list_includes_kit_kind_and_natal_theme(admin_client: TestClient, db: Session) -> None:
    kit = Product(
        name="Kit de Natal",
        slug=f"kit-{uuid4().hex[:8]}",
        short_description="dois pães",
        featured_image_alt="caixa",
        editorial_status=EditorialStatus.PUBLISHED.value,
        is_available=True,
        kind="kit",
        promo_theme="natal",
        kit_eligible=False,
    )
    db.add(kit)
    db.commit()
    headers = _headers(admin_client)
    listing = admin_client.get("/api/v1/admin/products", headers=headers)
    assert listing.status_code == 200, listing.text
    found = next(item for item in listing.json()["items"] if item["id"] == str(kit.id))
    assert found["kind"] == "kit"
    assert found["promo_theme"] == "natal"


def test_published_without_orders_is_deleted(admin_client: TestClient, db: Session) -> None:
    product, _variant = _bread(db, "Pão sem pedido")
    db.commit()
    headers = _headers(admin_client)
    deleted = admin_client.delete(f"/api/v1/admin/products/{product.id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json() == {"result": "deleted"}
    assert admin_client.get(f"/api/v1/admin/products/{product.id}", headers=headers).status_code == 404


def test_draft_without_orders_is_deleted(admin_client: TestClient, db: Session) -> None:
    product, _variant = _bread(db, "Rascunho sem pedido", EditorialStatus.DRAFT.value)
    db.commit()
    headers = _headers(admin_client)
    deleted = admin_client.delete(f"/api/v1/admin/products/{product.id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json() == {"result": "deleted"}


def test_published_with_orders_is_archived(admin_client: TestClient, db: Session) -> None:
    product, variant = _bread(db, "Pão com pedido")
    _order_item(db, product, variant)
    db.commit()
    headers = _headers(admin_client)
    archived = admin_client.delete(f"/api/v1/admin/products/{product.id}", headers=headers)
    assert archived.status_code == 200, archived.text
    assert archived.json() == {"result": "archived"}
    detail = admin_client.get(f"/api/v1/admin/products/{product.id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["editorial_status"] == "archived"
    event = db.scalar(
        select(ProductEvent.id).where(
            ProductEvent.product_id == product.id,
            ProductEvent.action == ProductEventAction.ARCHIVED.value,
        )
    )
    assert event is not None


def test_archived_without_orders_is_deleted(admin_client: TestClient, db: Session) -> None:
    product, _variant = _bread(db, "Arquivado sem pedido", EditorialStatus.ARCHIVED.value)
    db.commit()
    headers = _headers(admin_client)
    deleted = admin_client.delete(f"/api/v1/admin/products/{product.id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json() == {"result": "deleted"}


def test_archived_with_orders_stays(admin_client: TestClient, db: Session) -> None:
    product, variant = _bread(db, "Arquivado com pedido", EditorialStatus.ARCHIVED.value)
    _order_item(db, product, variant)
    db.commit()
    headers = _headers(admin_client)
    blocked = admin_client.delete(f"/api/v1/admin/products/{product.id}", headers=headers)
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "tem pedidos; fica arquivado para o histórico"
    assert admin_client.get(f"/api/v1/admin/products/{product.id}", headers=headers).status_code == 200


def test_showcase_product_cannot_be_deleted(admin_client: TestClient, db: Session) -> None:
    product, _variant = _bread(db, "Pão na vitrine")
    slot = db.get(ShowcaseSlot, 1)
    if slot is None:
        db.add(ShowcaseSlot(position=1, product_id=product.id))
    else:
        slot.product_id = product.id
    db.commit()
    headers = _headers(admin_client)
    blocked = admin_client.delete(f"/api/v1/admin/products/{product.id}", headers=headers)
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "tire da vitrine antes de apagar"
    assert admin_client.get(f"/api/v1/admin/products/{product.id}", headers=headers).status_code == 200
