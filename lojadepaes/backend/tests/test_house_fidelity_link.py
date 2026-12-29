from datetime import UTC, date, datetime

import pytest
from app.core.config import get_settings
from app.db.session import reset_engine
from app.domain.house_fidelity_ledger import reconcile_order
from app.main import create_app
from app.models.house_fidelity import (
    HouseFidelityAdjustment,
    HouseFidelityEnrollment,
    HouseFidelityEvent,
)
from app.models.orders import Order
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from tests.admin_client import TEST_ADMIN_HASH, TEST_ADMIN_USER, TEST_SESSION_SECRET, login
from tests.test_house_fidelity_ledger import (
    _account,
    _campaign,
    _close,
    _order,
    _pay,
    _product,
    _settings,
)


@pytest.fixture
def fidelity_shop(db: Session, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    del db
    monkeypatch.setenv("LOJADEPAES_ADMIN_SESSION_SECRET", TEST_SESSION_SECRET)
    monkeypatch.setenv("LOJADEPAES_CUSTOMER_IDENTITY_SECRET", TEST_SESSION_SECRET)
    monkeypatch.setenv("LOJADEPAES_HOUSE_FIDELITY_ACTIVE", "true")
    monkeypatch.setenv("LOJADEPAES_PUBLIC_PAYMENTS_ENABLED", "false")
    monkeypatch.setenv("LOJADEPAES_ADMIN_USERNAME", TEST_ADMIN_USER)
    monkeypatch.setenv("LOJADEPAES_ADMIN_PASSWORD_HASH", TEST_ADMIN_HASH)
    get_settings.cache_clear()
    reset_engine()
    with TestClient(create_app()) as client:
        yield client
    get_settings.cache_clear()
    reset_engine()


def _points(db: Session, order_id) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(HouseFidelityEvent)
            .where(
                HouseFidelityEvent.order_id == order_id,
                HouseFidelityEvent.kind == "qualify",
                HouseFidelityEvent.status == "applied",
            )
        )
        or 0
    )


def _link(client: TestClient, csrf: str, account_id, reference: str):
    return client.post(
        "/api/v1/promotions/house-fidelity/admin/link-order",
        json={"account_id": str(account_id), "public_reference": reference},
        headers={"X-CSRF-Token": csrf},
    )


def test_accepted_paid_link_counts_one_point_and_repeat_does_not(
    fidelity_shop: TestClient, db: Session
) -> None:
    campaign = _campaign(db)
    account = _account(db)
    variant = _product(db)
    order = _order(db, account, campaign, variant, opt_in=False)
    order.requested_date = date(2026, 12, 6)
    _pay(db, order)
    _close(db, order)
    db.commit()
    csrf = login(fidelity_shop)
    detail = fidelity_shop.get(
        f"/api/v1/promotions/house-fidelity/admin/participants/{account.id}",
        headers={"X-CSRF-Token": csrf},
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["unlinked_orders"] == [
        {
            "public_reference": order.public_reference,
            "requested_date": "2026-12-06",
            "status_label": "Aceito · Pago",
            "countable_now": True,
            "note": None,
        }
    ]
    linked = _link(fidelity_shop, csrf, account.id, order.public_reference)
    assert linked.status_code == 200, linked.text
    assert linked.json()["ok"] is True
    assert linked.json()["stamped"] is True
    db.expire_all()
    assert _points(db, order.id) == 1
    fresh = db.get(Order, order.id)
    assert fresh.fidelity_opt_in is True
    assert fresh.fidelity_account_id == account.id
    assert fresh.fidelity_campaign_id == campaign.id
    assert fresh.fidelity_rules_version == campaign.rules_version
    assert (
        db.scalar(
            select(HouseFidelityEnrollment).where(
                HouseFidelityEnrollment.account_id == account.id,
                HouseFidelityEnrollment.campaign_id == campaign.id,
            )
        )
        is not None
    )
    adjustment = db.scalar(
        select(HouseFidelityAdjustment).where(HouseFidelityAdjustment.account_id == account.id)
    )
    assert adjustment.kind == "link_order"
    assert adjustment.reason == f"Compra {order.public_reference} ligada no backoffice"
    again = _link(fidelity_shop, csrf, account.id, order.public_reference)
    assert again.status_code == 200, again.text
    assert again.json()["stamped"] is True
    db.expire_all()
    assert _points(db, order.id) == 1
    assert (
        db.scalar(
            select(func.count())
            .select_from(HouseFidelityAdjustment)
            .where(
                HouseFidelityAdjustment.account_id == account.id,
                HouseFidelityAdjustment.kind == "link_order",
            )
        )
        == 1
    )
    after = fidelity_shop.get(
        f"/api/v1/promotions/house-fidelity/admin/participants/{account.id}",
        headers={"X-CSRF-Token": csrf},
    )
    assert after.json()["unlinked_orders"] == []


def test_other_email_is_refused(fidelity_shop: TestClient, db: Session) -> None:
    campaign = _campaign(db)
    account = _account(db)
    variant = _product(db)
    order = _order(db, account, campaign, variant, opt_in=False)
    order.customer_email = "outro@lojadepaes.com.br"
    _pay(db, order)
    _close(db, order)
    db.commit()
    csrf = login(fidelity_shop)
    refused = _link(fidelity_shop, csrf, account.id, order.public_reference)
    assert refused.status_code == 409
    assert refused.json()["detail"] == "Esta compra foi feita com outro e-mail."
    db.expire_all()
    assert db.get(Order, order.id).fidelity_account_id is None
    assert _points(db, order.id) == 0


def test_cancelled_order_is_refused(fidelity_shop: TestClient, db: Session) -> None:
    campaign = _campaign(db)
    account = _account(db)
    variant = _product(db)
    order = _order(db, account, campaign, variant, opt_in=False)
    order.status = "cancelled"
    _pay(db, order)
    db.commit()
    csrf = login(fidelity_shop)
    refused = _link(fidelity_shop, csrf, account.id, order.public_reference)
    assert refused.status_code == 422
    assert "cancelado" in refused.json()["detail"].lower()
    db.expire_all()
    assert db.get(Order, order.id).fidelity_account_id is None
    assert _points(db, order.id) == 0


def test_unpaid_links_without_stamp_and_scores_after_payment(
    fidelity_shop: TestClient, db: Session
) -> None:
    campaign = _campaign(db)
    account = _account(db)
    variant = _product(db)
    order = _order(db, account, campaign, variant, opt_in=False)
    _close(db, order)
    db.commit()
    csrf = login(fidelity_shop)
    linked = _link(fidelity_shop, csrf, account.id, order.public_reference)
    assert linked.status_code == 200, linked.text
    assert linked.json()["stamped"] is False
    db.expire_all()
    fresh = db.get(Order, order.id)
    assert fresh.fidelity_account_id == account.id
    assert fresh.fidelity_opt_in is True
    assert _points(db, fresh.id) == 0
    detail = fidelity_shop.get(
        f"/api/v1/promotions/house-fidelity/admin/participants/{account.id}",
        headers={"X-CSRF-Token": csrf},
    )
    assert detail.json()["unlinked_orders"] == []
    _pay(db, fresh)
    reconcile_order(db, _settings(), fresh)
    db.flush()
    assert _points(db, fresh.id) == 1


def test_order_before_campaign_is_refused(fidelity_shop: TestClient, db: Session) -> None:
    campaign = _campaign(db)
    account = _account(db)
    variant = _product(db)
    order = _order(
        db,
        account,
        campaign,
        variant,
        opt_in=False,
        created_at=datetime(2025, 12, 1, tzinfo=UTC),
    )
    _pay(db, order)
    _close(db, order)
    db.commit()
    csrf = login(fidelity_shop)
    refused = _link(fidelity_shop, csrf, account.id, order.public_reference)
    assert refused.status_code == 422
    assert "campanha" in refused.json()["detail"].lower()
    db.expire_all()
    assert _points(db, order.id) == 0
