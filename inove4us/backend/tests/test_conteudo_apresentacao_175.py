"""175 — GET /api/daily/<id>/conteudo-apresentacao (só cache + catálogo, sem IA)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("EMAIL_DEV_MODE", "1")
os.environ.setdefault("SECRET_KEY", "test-secret-175")


@pytest.fixture()
def app():
    from app import create_app

    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


def _session_user(client, id_clie=21):
    with client.session_transaction() as sess:
        sess["user"] = {
            "id_clie": id_clie,
            "nome_clie": "Homologador",
            "mail_clie": "homologador@leaction.com.br",
        }


def _aula_row(*, id_=15, id_clie=21, codes=None, ementa="Equações do 1º grau", turma="8º ano A"):
    return {
        "id": id_,
        "id_clie": id_clie,
        "turma_nome": turma,
        "tema_aula": "EF08MA01 · Propriedades",
        "ementa_topico": ementa,
        "habilidades_bncc": codes if codes is not None else ["EF08MA01", "EF99ZZ99"],
        "objetivo_aprendizagem": "",
        "conteudo_essencial": "",
        "disciplina_id": 10,
        "dinamica_ativa_id": "agil_minute_paper",
        "status": "planejado",
    }


class _Ctx:
    def __init__(self, conn):
        self._conn = conn

    def __enter__(self):
        return self._conn

    def __exit__(self, *args):
        return False


def _mock_conn(row):
    cur = MagicMock()
    cur.fetchone.return_value = row
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    conn.cursor.return_value.__exit__.return_value = False
    return conn, cur


def test_conteudo_apresentacao_mix_cache_e_ementa(client):
    """1 código em cache, 1 sem cache, + ementa; ia_called=false."""
    _session_user(client, 21)
    row = _aula_row()
    conn, _cur = _mock_conn(row)

    catalog = {
        "EF08MA01": {"tema": "Propriedades da igualdade", "texto_oficial": "Oficial MA01"},
        "EF99ZZ99": {"tema": "Tema sem cache", "texto_oficial": "Oficial ZZ99"},
    }

    def fake_cache(_cur, *, fonte, habilidade_codigo, nivel_turma=""):
        if str(habilidade_codigo).upper() == "EF08MA01":
            return {"pontos_chave": ["a"], "vocabulario": ["x"]}
        return None

    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.daily_routes._prepare_conn"),
        patch("services.roteiro_conteudo_service.ensure_cache_table", lambda _c: None),
        patch("routes.daily_routes._disciplina_nome_da_aula", return_value="Matemática"),
        patch("routes.daily_routes._catalog_meta_por_codigo", return_value=catalog),
        patch("routes.daily_routes._cache_conteudo_sugerido", side_effect=fake_cache),
    ):
        res = client.get("/api/daily/15/conteudo-apresentacao")

    assert res.status_code == 200, res.get_data(as_text=True)
    data = res.get_json()
    assert data["success"] is True
    assert data["ia_called"] is False
    temas = data["temas"]
    assert len(temas) == 3
    assert temas[0]["codigo"] == "EF08MA01"
    assert temas[0]["fonte"] == "bncc"
    assert temas[0]["cached"] is True
    assert temas[0]["conteudo"]["pontos_chave"] == ["a"]
    assert temas[0]["texto_oficial"] == "Oficial MA01"
    assert temas[1]["codigo"] == "EF99ZZ99"
    assert temas[1]["cached"] is False
    assert temas[1]["conteudo"] is None
    assert temas[2]["fonte"] == "ementa"
    assert temas[2]["codigo"] == ""
    assert temas[2]["texto_oficial"] == "Equações do 1º grau"


def test_conteudo_apresentacao_outro_professor(client):
    _session_user(client, 21)
    conn, _cur = _mock_conn(_aula_row(id_clie=99))

    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.daily_routes._prepare_conn"),
        patch("services.roteiro_conteudo_service.ensure_cache_table", lambda _c: None),
    ):
        res = client.get("/api/daily/15/conteudo-apresentacao")

    assert res.status_code in (401, 403, 404)
    body = res.get_json() or {}
    assert body.get("success") is False


def test_conteudo_apresentacao_aula_inexistente(client):
    _session_user(client, 21)
    conn, _cur = _mock_conn(None)

    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.daily_routes._prepare_conn"),
        patch("services.roteiro_conteudo_service.ensure_cache_table", lambda _c: None),
    ):
        res = client.get("/api/daily/999999/conteudo-apresentacao")

    assert res.status_code == 404
