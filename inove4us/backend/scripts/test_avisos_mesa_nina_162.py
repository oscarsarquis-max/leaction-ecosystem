"""GET /api/avisos-mesa — devolutiva Nina com/sem escola (prompt 162)."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("CRM_TRACKING_SECRET", "nina-test-secret")

from flask import Flask

from agenda_routes import agenda_bp


INST_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
INST_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"


def _client():
    app = Flask(__name__)
    app.secret_key = "t"
    app.register_blueprint(agenda_bp)
    return app.test_client()


def _conn_with_side_effect(fetchone_vals, fetchall_vals):
    """Cursor: DDL×2 + SELECT ctdi + SELECT avisos."""
    cur = MagicMock()
    cur.__enter__ = MagicMock(return_value=cur)
    cur.__exit__ = MagicMock(return_value=False)
    cur.fetchone.side_effect = list(fetchone_vals)
    cur.fetchall.side_effect = list(fetchall_vals)
    conn = MagicMock()
    conn.__enter__ = MagicMock(return_value=conn)
    conn.__exit__ = MagicMock(return_value=False)
    conn.cursor.return_value = cur
    return conn, cur


def _aviso(aid, tipo, prof, texto="oi", inst=None):
    return {
        "id": UUID(aid) if isinstance(aid, str) and len(aid) == 36 else aid,
        "texto": texto,
        "disciplina_nome": None,
        "turma_nome": None,
        "synced_at": datetime(2026, 11, 30, 15, 0, tzinfo=timezone.utc),
        "professor_b2c_id": prof,
        "tipo": tipo,
        "meta_json": {"retorno_texto": texto} if tipo == "resposta_feedback_nina" else {},
        "instituicao_b2b_id": inst,
    }


def test_sem_escola_so_devolutiva_propria():
    nina_own = _aviso(
        "11111111-1111-1111-1111-111111111111",
        "resposta_feedback_nina",
        17,
        "Resposta do feedback 6",
    )
    conn, cur = _conn_with_side_effect(
        fetchone_vals=[{"instituicao_b2b_id": None}],
        fetchall_vals=[[nina_own]],
    )
    with patch("agenda_routes.get_conn", return_value=conn):
        client = _client()
        with client.session_transaction() as sess:
            sess["user"] = {"id_clie": 17, "mail_clie": "oscar@oscarsarquis.com.br"}
        res = client.get("/api/avisos-mesa")
    assert res.status_code == 200, res.get_data(as_text=True)
    body = res.get_json()
    assert body["success"] is True
    assert len(body["avisos"]) == 1
    assert body["avisos"][0]["tipo"] == "resposta_feedback_nina"
    assert body["avisos"][0]["professor_b2c_id"] == 17

    # Último SELECT: só nina do id_clie (sem instituição)
    sql = cur.execute.call_args_list[-1][0][0]
    params = cur.execute.call_args_list[-1][0][1]
    assert "resposta_feedback_nina" in sql
    assert "instituicao_b2b_id = %s" not in sql.replace("\n", " ")
    assert params == (17,)


def test_com_escola_comunicados_mais_nina():
    com = _aviso(
        "22222222-2222-2222-2222-222222222222",
        "geral",
        None,
        "Comunicado da escola A",
        INST_A,
    )
    nina = _aviso(
        "33333333-3333-3333-3333-333333333333",
        "resposta_feedback_nina",
        17,
        "Devolutiva Nina",
    )
    conn, cur = _conn_with_side_effect(
        fetchone_vals=[{"instituicao_b2b_id": INST_A}],
        fetchall_vals=[[nina, com]],
    )
    with patch("agenda_routes.get_conn", return_value=conn):
        client = _client()
        with client.session_transaction() as sess:
            sess["user"] = {"id_clie": 17, "mail_clie": "oscar@oscarsarquis.com.br"}
        res = client.get("/api/avisos-mesa")
    assert res.status_code == 200
    body = res.get_json()
    tipos = {a["tipo"] for a in body["avisos"]}
    assert "resposta_feedback_nina" in tipos
    assert "geral" in tipos

    sql = cur.execute.call_args_list[-1][0][0]
    params = cur.execute.call_args_list[-1][0][1]
    assert "resposta_feedback_nina" in sql
    assert "instituicao_b2b_id = %s::uuid" in sql
    # escola do professor + id_clie (comunicado) + id_clie (nina)
    assert params == (INST_A, 17, 17)
    assert INST_B not in params


def test_sem_escola_nao_traz_comunicado_escolar():
    """Sem vínculo: ramo else — SQL não filtra por instituição (só nina)."""
    conn, cur = _conn_with_side_effect(
        fetchone_vals=[{"instituicao_b2b_id": None}],
        fetchall_vals=[[]],
    )
    with patch("agenda_routes.get_conn", return_value=conn):
        client = _client()
        with client.session_transaction() as sess:
            sess["user"] = {"id_clie": 99, "mail_clie": "solo@example.com"}
        res = client.get("/api/avisos-mesa")
    assert res.status_code == 200
    assert res.get_json()["avisos"] == []
    sql = cur.execute.call_args_list[-1][0][0]
    assert "tipo = 'resposta_feedback_nina'" in sql
    assert cur.execute.call_args_list[-1][0][1] == (99,)


def main() -> None:
    test_sem_escola_so_devolutiva_propria()
    test_com_escola_comunicados_mais_nina()
    test_sem_escola_nao_traz_comunicado_escolar()
    print("test_avisos_mesa_nina_162.py ok")


if __name__ == "__main__":
    main()
