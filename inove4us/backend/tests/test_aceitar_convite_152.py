"""152 — aceite de convite seguro (sessão + pending + School antes do bind)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("SECRET_KEY", "test-secret-152")

HELENITA = "e9aeac41-55aa-4eab-b223-f9f03be2fea0"
OUTRA = "11111111-1111-4111-8111-111111111111"


@pytest.fixture()
def app():
    from app import create_app

    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture()
def authed(app):
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["user"] = {
            "id_clie": 42,
            "mail_clie": "prof@escola.com",
            "nome_clie": "Prof",
            "creditos_ia": 1,
            "plan_tier": "starter",
            "nina_onboarding_done": False,
            "is_institutional": False,
            "instituicao_b2b_id": None,
            "institutional_name": None,
        }
    return client


def test_aceitar_sem_pending_403_sem_bind(authed):
    with patch(
        "routes.school_bridge_routes.accept_invite_for_cliente",
        return_value={
            "ok": False,
            "reason": "convite_nao_encontrado",
            "code": "convite_nao_encontrado",
        },
    ) as accept:
        res = authed.post(
            "/api/school/aceitar-convite",
            json={"instituicao_id": OUTRA, "email": "outro@x.com"},
        )
    assert res.status_code == 403
    assert res.get_json().get("code") == "convite_nao_encontrado"
    # corpo com outra escola é ignorado na rota — só id_clie/mail da sessão
    kwargs = accept.call_args.kwargs
    assert kwargs.get("id_clie") == 42
    assert kwargs.get("email") == "prof@escola.com"
    assert "instituicao_id" not in kwargs or kwargs.get("instituicao_id") is None


def test_aceitar_pending_school_ok_bind(authed):
    with (
        patch(
            "routes.school_bridge_routes.accept_invite_for_cliente",
            return_value={
                "ok": True,
                "instituicao_b2b_id": HELENITA,
                "bind": {"ok": True},
            },
        ),
        patch(
            "routes.school_bridge_routes._refresh_session_user",
            return_value={
                "id_clie": 42,
                "mail_clie": "prof@escola.com",
                "instituicao_b2b_id": HELENITA,
                "is_institutional": True,
            },
        ),
    ):
        res = authed.post("/api/school/aceitar-convite", json={})
    assert res.status_code == 200
    assert res.get_json().get("ok") is True


def test_aceitar_school_erro_502(authed):
    with patch(
        "routes.school_bridge_routes.accept_invite_for_cliente",
        return_value={
            "ok": False,
            "reason": "school_indisponivel",
            "code": "school_indisponivel",
        },
    ):
        res = authed.post("/api/school/aceitar-convite", json={})
    assert res.status_code == 502
    assert res.get_json().get("code") == "school_indisponivel"


def test_accept_invite_logic_ignora_instituicao_do_corpo():
    from services import school_academic_mirror as m

    cliente = {
        "id_clie": 42,
        "mail_clie": "prof@escola.com",
        "instituicao_b2b_id": None,
        "institutional_name": None,
    }
    pending = [
        {
            "id": 1,
            "payload": {
                "instituicao_id": HELENITA,
                "vinculo_id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
                "instituicao_nome": "Helenita",
            },
        }
    ]
    binds = []

    def fake_bind(**kwargs):
        binds.append(kwargs)
        return {"ok": True, **kwargs}

    with (
        patch.object(m, "ensure_instituicao_b2b_columns"),
        patch.object(m, "get_conn") as get_conn,
        patch.object(m, "dispatch_invite_accepted", return_value={"ok": True, "body": {"handled": True}}),
        patch.object(m, "bind_professor_to_institution", side_effect=fake_bind),
        patch.object(m, "replay_pending_allocations", return_value={"ok": True, "replayed": 0}),
    ):
        # get_conn yields cursor for SELECT cliente, SELECT pending, UPDATE pending
        class Cur:
            def __init__(self):
                self._n = 0

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, *a, **k):
                self._n += 1

            def fetchone(self):
                return cliente

            def fetchall(self):
                return pending

        class Conn:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def cursor(self, **k):
                return Cur()

        get_conn.return_value = Conn()
        out = m.accept_invite_for_cliente(
            id_clie=42,
            email="prof@escola.com",
            instituicao_id=OUTRA,  # deve ser ignorado
        )

    assert out.get("ok") is True
    assert out.get("instituicao_b2b_id") == HELENITA
    assert binds and binds[0]["instituicao_b2b_id"] == HELENITA


def test_accept_invite_sem_pending_403_logic():
    from services import school_academic_mirror as m

    cliente = {
        "id_clie": 42,
        "mail_clie": "prof@escola.com",
        "instituicao_b2b_id": None,
        "institutional_name": None,
    }

    class Cur:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, *a, **k):
            pass

        def fetchone(self):
            return cliente

        def fetchall(self):
            return []

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def cursor(self, **k):
            return Cur()

    with (
        patch.object(m, "ensure_instituicao_b2b_columns"),
        patch.object(m, "get_conn", return_value=Conn()),
        patch.object(m, "bind_professor_to_institution") as bind,
        patch.object(m, "dispatch_invite_accepted") as disp,
    ):
        out = m.accept_invite_for_cliente(
            id_clie=42,
            email="prof@escola.com",
            instituicao_id=OUTRA,
        )
    assert out.get("code") == "convite_nao_encontrado"
    bind.assert_not_called()
    disp.assert_not_called()


def test_accept_invite_school_down_sem_bind():
    from services import school_academic_mirror as m

    cliente = {
        "id_clie": 42,
        "mail_clie": "prof@escola.com",
        "instituicao_b2b_id": None,
        "institutional_name": None,
    }
    pending = [{"id": 1, "payload": {"instituicao_id": HELENITA}}]

    class Cur:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, *a, **k):
            pass

        def fetchone(self):
            return cliente

        def fetchall(self):
            return pending

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def cursor(self, **k):
            return Cur()

    with (
        patch.object(m, "ensure_instituicao_b2b_columns"),
        patch.object(m, "get_conn", return_value=Conn()),
        patch.object(
            m,
            "dispatch_invite_accepted",
            return_value={"ok": False, "error": "timeout"},
        ),
        patch.object(m, "bind_professor_to_institution") as bind,
    ):
        out = m.accept_invite_for_cliente(id_clie=42, email="prof@escola.com")
    assert out.get("code") == "school_indisponivel"
    bind.assert_not_called()


def test_accept_invite_vinculo_not_found_403_marca_pending():
    """155 — School handled:false reason=vinculo_not_found → 403, sem bind, pending processado."""
    from services import school_academic_mirror as m

    cliente = {
        "id_clie": 42,
        "mail_clie": "prof@escola.com",
        "instituicao_b2b_id": None,
        "institutional_name": None,
    }
    pending = [{"id": 1, "payload": {"instituicao_id": HELENITA}}]
    marked = []

    class Cur:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql, params=None):
            if "processed_at" in str(sql):
                marked.append(True)

        def fetchone(self):
            return cliente

        def fetchall(self):
            return pending

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def cursor(self, **k):
            return Cur()

    school_ack = {
        "ok": True,
        "status_code": 200,
        "body": {
            "status": "received",
            "result": {"handled": False, "reason": "vinculo_not_found"},
        },
    }
    with (
        patch.object(m, "ensure_instituicao_b2b_columns"),
        patch.object(m, "get_conn", return_value=Conn()),
        patch.object(m, "dispatch_invite_accepted", return_value=school_ack),
        patch.object(m, "bind_professor_to_institution") as bind,
    ):
        out = m.accept_invite_for_cliente(id_clie=42, email="prof@escola.com")
        res = None
        # rota HTTP
        from app import create_app

        app = create_app()
        app.config["TESTING"] = True
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["user"] = {
                "id_clie": 42,
                "mail_clie": "prof@escola.com",
                "nome_clie": "Prof",
                "creditos_ia": 1,
                "plan_tier": "starter",
            }
        with patch(
            "routes.school_bridge_routes.accept_invite_for_cliente",
            return_value=out,
        ):
            res = client.post("/api/school/aceitar-convite", json={})

    assert out.get("code") == "convite_nao_encontrado"
    bind.assert_not_called()
    assert marked, "pending deveria ser marcado processado"
    assert res is not None and res.status_code == 403
    assert res.get_json().get("code") == "convite_nao_encontrado"
