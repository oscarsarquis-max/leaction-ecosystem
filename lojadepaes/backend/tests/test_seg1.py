from datetime import timedelta
from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.domain.actionhub_client import HubCheckoutResult, HubUnavailableError
from app.domain.email_address import EMAIL_MISSING, assert_deliverable_email
from app.domain.errors import ConfirmationError
from app.domain.orders import cancel_order, confirm_order
from app.domain.pix_timeout import release_unpaid_auto_accepted
from app.domain.storefront_orders import submit_order
from app.models.orders import Order, OrderStatusHistory
from app.models.payments import PaymentRecord
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.contract.support import send_confirmed, variant
from tests.db_fixtures import NEW_ORDER_ADDRESS
from tests.test_storefront import _next_wednesday, _product, shop_client


def test_reserved_email_is_refused() -> None:
    for address in (
        "sonda@example.com",
        "sonda@example.net",
        "sonda@example.org",
        "sonda@foo.example",
        "sonda@padaria.test",
        "sonda@caixa.invalid",
        "sonda@casa.localhost",
    ):
        with pytest.raises(ConfirmationError, match=EMAIL_MISSING):
            assert_deliverable_email(address)


def test_domain_without_mx_or_a_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOJADEPAES_EMAIL_DNS", "live")
    monkeypatch.setattr("app.domain.email_address.lookup_mx_or_a", lambda _domain: "no")
    with pytest.raises(ConfirmationError, match=EMAIL_MISSING):
        assert_deliverable_email("ana@dominio-sem-registro.seg1")


def test_dns_failure_accepts_and_logs(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setenv("LOJADEPAES_EMAIL_DNS", "live")
    monkeypatch.setattr("app.domain.email_address.lookup_mx_or_a", lambda _domain: "fail")
    with caplog.at_level("WARNING"):
        assert assert_deliverable_email("ana@lojadepaes.com.br") == "ana@lojadepaes.com.br"
    assert "dns_indisponivel" in caplog.text


def test_storefront_refuses_reserved_email(shop_client, db: Session) -> None:
    item = _product(db)
    db.commit()
    day = _next_wednesday()
    quote = shop_client.post(
        "/api/v1/storefront/quote",
        json={"requested_date": day, "items": [{"variant_id": str(item.id), "quantity": 1}]},
    )
    assert quote.status_code == 200, quote.text
    created = shop_client.post(
        "/api/v1/storefront/orders",
        json={
            "requested_date": day,
            "items": [{"variant_id": str(item.id), "quantity": 1}],
            "quoted_cents": quote.json()["total_cents"],
            "customer_name": "Sonda",
            "customer_email": "sonda@example.com",
            "idempotency_key": uuid4().hex,
            **NEW_ORDER_ADDRESS,
        },
    )
    assert created.status_code == 422
    assert created.json()["detail"] == EMAIL_MISSING


def _age(db: Session, order: Order) -> None:
    order.confirmed_at = order.confirmed_at - timedelta(hours=3)
    db.flush()


def test_timeout_cancels_unpaid_auto_accept(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    order = send_confirmed(db, key=f"seg1-auto-{uuid4().hex[:8]}")
    _age(db, order)
    monkeypatch.setattr(
        "app.domain.pix_timeout.lookup_amount_checkout",
        lambda *_a, **_k: HubCheckoutResult(
            order_id="hub",
            status="PENDING",
            checkout_url=None,
            amount_cents=2490,
            reused=True,
            method="pix",
        ),
    )
    released = release_unpaid_auto_accepted(db, get_settings())
    db.flush()
    db.refresh(order)
    assert released == 1
    assert order.status == "cancelled"
    assert order.cancellation_reason == "Pix não pago em 2 h"
    assert order.holds_capacity is False
    history = list(db.scalars(select(OrderStatusHistory).where(OrderStatusHistory.order_id == order.id)))
    assert any(row.actor_ref == "system:payment-timeout" for row in history)


def test_timeout_skips_paid_and_admin_accepted(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    paid = send_confirmed(db, key=f"seg1-paid-{uuid4().hex[:8]}")
    _age(db, paid)
    db.add(
        PaymentRecord(
            order_id=paid.id,
            provider="actionhub",
            expected_cents=paid.total_cents or 0,
            financial_status="paid",
            method="pix",
        )
    )
    held = variant(db, "Pão admin")
    payload = {
        "requested_date": _next_wednesday(),
        "items": [
            {
                "variant_id": str(held.id),
                "quantity": 1,
                "adaptation": {"text": "sem sal", "reason": "preference"},
            }
        ],
        "quoted_cents": held.price_cents,
        "customer_name": "Cliente Admin",
        "customer_email": "admin.aceite@lojadepaes.com.br",
        "idempotency_key": f"seg1-admin-{uuid4().hex[:8]}",
        **NEW_ORDER_ADDRESS,
    }
    admin_order, _token = submit_order(db, get_settings(), payload)
    confirm_order(db, admin_order.id, actor_ref="admin:teste")
    _age(db, admin_order)
    monkeypatch.setattr("app.domain.pix_timeout.lookup_amount_checkout", lambda *_a, **_k: None)
    released = release_unpaid_auto_accepted(db, get_settings())
    db.refresh(paid)
    db.refresh(admin_order)
    assert released == 0
    assert paid.status == "confirmed"
    assert admin_order.status == "confirmed"


def test_cancel_calls_hub(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    order = send_confirmed(db, key=f"seg1-cancel-{uuid4().hex[:8]}")
    db.add(
        PaymentRecord(
            order_id=order.id,
            provider="actionhub",
            expected_cents=order.total_cents or 0,
            financial_status="pending",
            method="pix",
            external_reference="hub-order-1",
            idempotency_key="pay-1",
        )
    )
    db.flush()
    called: list[str] = []

    def _cancel(_settings, hub_order_id: str) -> None:
        called.append(hub_order_id)

    monkeypatch.setattr("app.domain.actionhub_client.cancel_amount_checkout", _cancel)
    cancel_order(db, order.id, "teste", actor_ref="admin:teste")
    assert called == ["hub-order-1"]


def test_cancel_keeps_going_when_hub_fails(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    order = send_confirmed(db, key=f"seg1-hubfail-{uuid4().hex[:8]}")
    db.add(
        PaymentRecord(
            order_id=order.id,
            provider="actionhub",
            expected_cents=order.total_cents or 0,
            financial_status="pending",
            method="pix",
            external_reference="hub-order-2",
            idempotency_key="pay-2",
        )
    )
    db.flush()

    def _boom(*_a, **_k):
        raise HubUnavailableError("fora")

    monkeypatch.setattr("app.domain.actionhub_client.cancel_amount_checkout", _boom)
    cancel_order(db, order.id, "teste", actor_ref="admin:teste")
    db.refresh(order)
    assert order.status == "cancelled"
    history = list(db.scalars(select(OrderStatusHistory).where(OrderStatusHistory.order_id == order.id)))
    assert any("Hub: falha ao cancelar Pix pendente" in (row.reason or "") for row in history)
