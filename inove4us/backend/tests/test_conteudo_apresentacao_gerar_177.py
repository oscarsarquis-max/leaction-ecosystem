"""177 — POST /api/daily/<id>/conteudo-apresentacao/gerar."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("EMAIL_DEV_MODE", "1")
os.environ.setdefault("SECRET_KEY", "test-secret-177")


@pytest.fixture()
def app():
    from app import create_app

    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


def _session_user(client, id_clie=21, creditos=5):
    with client.session_transaction() as sess:
        sess["user"] = {
            "id_clie": id_clie,
            "nome_clie": "Homologador",
            "mail_clie": "homologador@leaction.com.br",
            "creditos_ia": creditos,
        }


def _aula_row(
    *,
    id_=15,
    id_clie=21,
    codes=None,
    essencial="",
    turma="6º ano A",
):
    return {
        "id": id_,
        "id_clie": id_clie,
        "turma_nome": turma,
        "tema_aula": "EF06MA14 · Propriedades",
        "ementa_topico": "Propriedades da igualdade",
        "habilidades_bncc": codes if codes is not None else ["EF06MA14"],
        "objetivo_aprendizagem": "",
        "conteudo_essencial": essencial,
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


def test_gerar_uma_vez_grava_cache_e_consome_credito(client):
    _session_user(client, 21, creditos=3)
    row = _aula_row(essencial="")
    conn, cur = _mock_conn(row)

    temas_sem = [
        {
            "fonte": "bncc",
            "codigo": "EF06MA14",
            "tema": "Propriedades da igualdade",
            "texto_oficial": "Oficial",
            "cached": False,
            "conteudo": None,
        }
    ]
    conteudo = {"pontos_chave": ["p1"], "vocabulario": ["v1"]}
    calls = {"n": 0}

    def fake_obter(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "success": True,
                "cached": False,
                "ia_called": True,
                "conteudo": conteudo,
                "texto_montado": "Pontos-chave\n• p1",
                "creditos_ia": 2,
                "fonte": "bncc",
                "cache_key": "k1",
            }
        return {
            "success": True,
            "cached": True,
            "ia_called": False,
            "conteudo": conteudo,
            "texto_montado": "Pontos-chave\n• p1",
            "fonte": "bncc",
            "cache_key": "k1",
        }

    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.daily_routes._prepare_conn"),
        patch("services.roteiro_conteudo_service.ensure_cache_table", lambda _c: None),
        patch(
            "routes.daily_routes._disciplina_meta_da_aula",
            return_value={"nome": "Matemática", "curso_nome": "Fundamental"},
        ),
        patch(
            "routes.daily_routes._temas_apresentacao_da_aula",
            return_value=(list(temas_sem), 0, "6º ano", "Matemática"),
        ),
        patch("routes.daily_routes._obter_ou_gerar_conteudo_sugerido", side_effect=fake_obter),
        patch("db.get_creditos_ia", return_value=2),
    ):
        res1 = client.post("/api/daily/15/conteudo-apresentacao/gerar")
        assert res1.status_code == 200, res1.get_data(as_text=True)
        d1 = res1.get_json()
        assert d1["ia_called"] is True
        assert d1["temas"][0]["conteudo"]["pontos_chave"] == ["p1"]
        assert d1["creditos_ia"] == 2
        # gravou conteudo_essencial
        assert cur.execute.called
        sqls = " ".join(str(c.args[0]) for c in cur.execute.call_args_list)
        assert "conteudo_essencial" in sqls

        # 2ª chamada: cache hit (ia_called false)
        temas_com = [
            {
                "fonte": "bncc",
                "codigo": "EF06MA14",
                "tema": "Propriedades da igualdade",
                "texto_oficial": "Oficial",
                "cached": True,
                "conteudo": conteudo,
            }
        ]
        with patch(
            "routes.daily_routes._temas_apresentacao_da_aula",
            return_value=(list(temas_com), 1, "6º ano", "Matemática"),
        ):
            res2 = client.post("/api/daily/15/conteudo-apresentacao/gerar")
    assert res2.status_code == 200
    d2 = res2.get_json()
    assert d2["ia_called"] is False
    assert calls["n"] == 1  # não gerou de novo


def test_gerar_sem_credito(client):
    _session_user(client, 21, creditos=0)
    conn, _cur = _mock_conn(_aula_row())
    temas_sem = [
        {
            "fonte": "bncc",
            "codigo": "EF06MA14",
            "tema": "Propriedades",
            "texto_oficial": "Oficial",
            "cached": False,
            "conteudo": None,
        }
    ]

    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.daily_routes._prepare_conn"),
        patch("services.roteiro_conteudo_service.ensure_cache_table", lambda _c: None),
        patch(
            "routes.daily_routes._disciplina_meta_da_aula",
            return_value={"nome": "Matemática", "curso_nome": "Fundamental"},
        ),
        patch(
            "routes.daily_routes._temas_apresentacao_da_aula",
            return_value=(list(temas_sem), 0, "6º ano", "Matemática"),
        ),
        patch(
            "routes.daily_routes._obter_ou_gerar_conteudo_sugerido",
            return_value={
                "success": False,
                "cached": False,
                "ia_called": False,
                "conteudo": None,
                "texto_montado": "",
                "error": "sem_credito",
                "creditos_ia": 0,
            },
        ),
        patch("db.get_creditos_ia", return_value=0),
    ):
        res = client.post("/api/daily/15/conteudo-apresentacao/gerar")
    assert res.status_code == 200
    data = res.get_json()
    assert data["temas"][0]["erro"] == "sem_credito"
    assert data["ia_called"] is False


def test_nao_sobrescreve_conteudo_essencial(client):
    _session_user(client, 21)
    row = _aula_row(essencial="Texto do professor já salvo")
    conn, cur = _mock_conn(row)
    temas_sem = [
        {
            "fonte": "bncc",
            "codigo": "EF06MA14",
            "tema": "Propriedades",
            "texto_oficial": "Oficial",
            "cached": False,
            "conteudo": None,
        }
    ]

    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.daily_routes._prepare_conn"),
        patch("services.roteiro_conteudo_service.ensure_cache_table", lambda _c: None),
        patch(
            "routes.daily_routes._disciplina_meta_da_aula",
            return_value={"nome": "Matemática", "curso_nome": "Fundamental"},
        ),
        patch(
            "routes.daily_routes._temas_apresentacao_da_aula",
            return_value=(list(temas_sem), 0, "6º ano", "Matemática"),
        ),
        patch(
            "routes.daily_routes._obter_ou_gerar_conteudo_sugerido",
            return_value={
                "success": True,
                "cached": False,
                "ia_called": True,
                "conteudo": {"pontos_chave": ["x"]},
                "texto_montado": "texto",
                "creditos_ia": 1,
            },
        ),
        patch("db.get_creditos_ia", return_value=1),
    ):
        res = client.post("/api/daily/15/conteudo-apresentacao/gerar")
    assert res.status_code == 200
    sqls = " ".join(str(c.args[0]) for c in cur.execute.call_args_list)
    assert "UPDATE public.inove_aulas_simples" not in sqls


def test_gerar_outro_professor(client):
    _session_user(client, 21)
    conn, _cur = _mock_conn(_aula_row(id_clie=99))
    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.daily_routes._prepare_conn"),
        patch("services.roteiro_conteudo_service.ensure_cache_table", lambda _c: None),
    ):
        res = client.post("/api/daily/15/conteudo-apresentacao/gerar")
    assert res.status_code in (401, 403, 404)
