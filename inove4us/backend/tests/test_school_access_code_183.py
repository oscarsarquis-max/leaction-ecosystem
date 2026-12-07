"""183 — evento SCHOOL_ACCESS_CODE no webhook do inove4us."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["EMAIL_DEV_MODE"] = "1"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from webhook_school_routes import (  # noqa: E402
    _handle_school_access_code,
    _handle_school_gestor_credentials,
)


def test_school_access_code_envia_em_dev():
    result = _handle_school_access_code(
        {
            "email": "gestor183@example.com",
            "codigo": "LA-ABC123",
            "escola_nome": "Escola Livre",
        }
    )
    assert result["handled"] is True
    assert result["event"] == "SCHOOL_ACCESS_CODE"
    assert result["sent"] is True
    assert result["channel"] == "dev_log"


def test_school_access_code_sem_codigo():
    result = _handle_school_access_code({"email": "gestor183@example.com"})
    assert result["handled"] is False


def test_credencial_do_gestor_nao_exige_senha():
    result = _handle_school_gestor_credentials(
        {
            "email": "gestor183@example.com",
            "acesso_url": "https://school.inove4us.com.br/acesso",
            "razao_social": "Escola Livre",
        }
    )
    assert result["handled"] is True
    assert result["sent"] is True
    assert "senha" not in (result.get("error") or "")
