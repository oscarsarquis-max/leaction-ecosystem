"""152 — auth por código (check-email / verify-code) sem abrir sessão no e-mail."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("EMAIL_DEV_MODE", "1")
os.environ.setdefault("SECRET_KEY", "test-secret-152")


@pytest.fixture()
def app():
    from app import create_app

    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


def _cliente(id_clie=7, email="oscar@example.com"):
    return {
        "id_clie": id_clie,
        "nome_clie": "Oscar",
        "mail_clie": email,
        "empresa_clie": "",
        "init_role": "solicitacao",
        "has_active_project": False,
        "creditos_ia": 1,
        "plan_tier": "starter",
        "nina_onboarding_done": False,
        "instituicao_b2b_id": None,
        "institutional_name": None,
    }


def test_check_email_existente_code_sent_sem_sessao(client):
    with (
        patch("app.find_cliente_by_email", return_value=_cliente()),
        patch("app._is_solicitacao_ativa", return_value=True),
        patch("app.access_code_age_seconds", return_value=120.0),
        patch("app.upsert_access_code", return_value="LA-ABC123") as upsert,
        patch("app.send_access_code_email", return_value={"channel": "dev_log"}),
    ):
        res = client.post("/api/auth/check-email", json={"email": "oscar@example.com"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "code_sent"
    assert data.get("dev_access_code") == "LA-ABC123"
    assert "Set-Cookie" not in res.headers or "inove4us_session" not in (
        res.headers.get("Set-Cookie") or ""
    )
    me = client.get("/api/auth/me").get_json()
    assert me.get("authenticated") is False
    upsert.assert_called_once()


def test_check_email_cooldown_resent_false(client):
    with (
        patch("app.find_cliente_by_email", return_value=_cliente()),
        patch("app._is_solicitacao_ativa", return_value=True),
        patch("app.access_code_age_seconds", return_value=10.0),
        patch("app.upsert_access_code") as upsert,
        patch("app.send_access_code_email") as send,
    ):
        res = client.post("/api/auth/check-email", json={"email": "oscar@example.com"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "code_sent"
    assert data.get("resent") is False
    upsert.assert_not_called()
    send.assert_not_called()


def test_verify_code_sucesso_abre_sessao(client):
    with patch("app.verify_access_code", return_value=_cliente()):
        res = client.post(
            "/api/auth/verify-code",
            json={"email": "oscar@example.com", "code": "LA-OKOKOK"},
        )
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "granted"
    me = client.get("/api/auth/me").get_json()
    assert me.get("authenticated") is True


def test_verify_code_reutilizado_falha(client):
    from db import AccessCodeError

    with patch(
        "app.verify_access_code",
        side_effect=AccessCodeError("Código inválido para este e-mail."),
    ):
        res = client.post(
            "/api/auth/verify-code",
            json={"email": "oscar@example.com", "code": "LA-USED01"},
        )
    assert res.status_code == 401
    assert res.get_json().get("error")


def test_verify_code_expirado(client):
    from db import AccessCodeError

    with patch(
        "app.verify_access_code",
        side_effect=AccessCodeError("Código expirado.", code="codigo_expirado"),
    ):
        res = client.post(
            "/api/auth/verify-code",
            json={"email": "oscar@example.com", "code": "LA-OLDOLD"},
        )
    assert res.status_code == 401
    assert res.get_json().get("code") == "codigo_expirado"


def test_verify_code_bloqueado_na_sexta(client):
    from db import AccessCodeError

    with patch(
        "app.verify_access_code",
        side_effect=AccessCodeError("bloqueado", code="codigo_bloqueado"),
    ):
        res = client.post(
            "/api/auth/verify-code",
            json={"email": "oscar@example.com", "code": "LA-XXXXXX"},
        )
    assert res.status_code == 401
    assert res.get_json().get("code") == "codigo_bloqueado"
