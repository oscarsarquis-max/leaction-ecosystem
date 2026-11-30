"""152 — regras de verify_access_code (uso único, expiração, bloqueio)."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from db import AccessCodeError, verify_access_code  # noqa: E402


def _run_verify(rows_sequence, execute_side=None):
    """rows_sequence: list of fetchone results in order."""
    cur = MagicMock()
    cur.__enter__ = MagicMock(return_value=cur)
    cur.__exit__ = MagicMock(return_value=False)
    cur.fetchone.side_effect = list(rows_sequence)
    if execute_side:
        cur.execute.side_effect = execute_side
    conn = MagicMock()
    conn.__enter__ = MagicMock(return_value=conn)
    conn.__exit__ = MagicMock(return_value=False)
    conn.cursor.return_value = cur
    with (
        patch("db.ensure_creditos_ia_column"),
        patch("db.get_conn", return_value=conn),
    ):
        return verify_access_code("oscar@example.com", "LA-ABC123"), cur


def test_codigo_certo_marca_usado():
    now = datetime.now(timezone.utc)
    row = {
        "id_clie": 7,
        "nome_clie": "Oscar",
        "mail_clie": "oscar@example.com",
        "empresa_clie": "",
        "init_role": "solicitacao",
        "has_active_project": False,
        "creditos_ia": 1,
        "plan_tier": "starter",
        "nina_onboarding_done": False,
        "access_code": "LA-ABC123",
        "tentativas": 0,
        "usado_em": None,
        "created_at": now,
    }
    # 1) SELECT join  2) expired check  3) UPDATE usado_em
    cliente, cur = _run_verify([row, {"expired": False}, None])
    assert cliente["id_clie"] == 7
    # última execute deve ser o UPDATE usado_em
    assert any("usado_em = now()" in str(c.args[0]) for c in cur.execute.call_args_list)


def test_codigo_reutilizado_falha():
    now = datetime.now(timezone.utc)
    row = {
        "id_clie": 7,
        "mail_clie": "oscar@example.com",
        "access_code": "LA-ABC123",
        "tentativas": 0,
        "usado_em": now,
        "created_at": now,
        "creditos_ia": 1,
        "plan_tier": "starter",
        "nina_onboarding_done": False,
        "nome_clie": "O",
        "empresa_clie": "",
        "init_role": "solicitacao",
        "has_active_project": False,
    }
    with pytest.raises(AccessCodeError):
        _run_verify([row, {"expired": False}])


def test_codigo_expirado():
    old = datetime.now(timezone.utc) - timedelta(minutes=20)
    row = {
        "id_clie": 7,
        "mail_clie": "oscar@example.com",
        "access_code": "LA-ABC123",
        "tentativas": 0,
        "usado_em": None,
        "created_at": old,
        "creditos_ia": 1,
        "plan_tier": "starter",
        "nina_onboarding_done": False,
        "nome_clie": "O",
        "empresa_clie": "",
        "init_role": "solicitacao",
        "has_active_project": False,
    }
    with pytest.raises(AccessCodeError) as ei:
        _run_verify([row, {"expired": True}])
    assert ei.value.code == "codigo_expirado"


def test_sexta_tentativa_bloqueada():
    now = datetime.now(timezone.utc)
    row = {
        "id_clie": 7,
        "mail_clie": "oscar@example.com",
        "access_code": "LA-ABC123",
        "tentativas": 5,
        "usado_em": None,
        "created_at": now,
        "creditos_ia": 1,
        "plan_tier": "starter",
        "nina_onboarding_done": False,
        "nome_clie": "O",
        "empresa_clie": "",
        "init_role": "solicitacao",
        "has_active_project": False,
    }
    with pytest.raises(AccessCodeError) as ei:
        _run_verify([row])
    assert ei.value.code == "codigo_bloqueado"


def test_quinto_erro_passa_a_bloquear():
    now = datetime.now(timezone.utc)
    row = {
        "id_clie": 7,
        "mail_clie": "oscar@example.com",
        "access_code": "LA-RIGHT1",
        "tentativas": 4,
        "usado_em": None,
        "created_at": now,
        "creditos_ia": 1,
        "plan_tier": "starter",
        "nina_onboarding_done": False,
        "nome_clie": "O",
        "empresa_clie": "",
        "init_role": "solicitacao",
        "has_active_project": False,
    }
    # wrong code → update tentativas returns 5
    with pytest.raises(AccessCodeError) as ei:
        _run_verify([row, {"expired": False}, {"tentativas": 5}])
    assert ei.value.code == "codigo_bloqueado"
