"""182 — Curso Aberto: disciplina, conteúdo sugerido e apresentação."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("EMAIL_DEV_MODE", "1")
os.environ.setdefault("SECRET_KEY", "test-secret-182")

PROGRAMA = [
    {"topico": "Voz", "objetivo": "Projetar a voz"},
    {"topico": "Postura", "objetivo": "Firmar o corpo"},
]


@pytest.fixture()
def app():
    from app import create_app

    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


def _session(client, id_clie=21):
    with client.session_transaction() as sess:
        sess["user"] = {
            "id_clie": id_clie,
            "nome_clie": "Professor",
            "mail_clie": "prof@example.com",
            "creditos_ia": 3,
        }


class _Ctx:
    def __init__(self, conn):
        self._conn = conn

    def __enter__(self):
        return self._conn

    def __exit__(self, *args):
        return False


def _conn(fetchone_side_effect):
    cur = MagicMock()
    cur.fetchone.side_effect = fetchone_side_effect
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    conn.cursor.return_value.__exit__.return_value = False
    return conn, cur


def _insert_disciplinas(cur):
    for call in cur.execute.call_args_list:
        sql = str(call.args[0]) if call.args else ""
        if "INSERT INTO public.inove_disciplinas" in sql:
            return call.args[1]
    raise AssertionError("insert da disciplina não aconteceu")


def test_criar_aberto_valido(client):
    _session(client)
    curso = {"id": 3, "instituicao_id": 8}
    salva = {"id": 9, "nome": "Oratória", "tipo_curriculo": "aberto", "ementa": None}
    conn, cur = _conn([curso, salva])
    payload = {
        "nome": "Oratória",
        "tipo_curriculo": "aberto",
        "publico": "9º ano",
        "programa": PROGRAMA,
        "ementa": "não deve gravar",
    }
    with patch("routes.cursos_disciplinas_routes.get_conn", return_value=_Ctx(conn)):
        res = client.post("/api/cursos/3/disciplinas", json=payload)
    assert res.status_code == 201, res.get_data(as_text=True)
    params = _insert_disciplinas(cur)
    assert params[5] is None
    assert params[6] == "aberto"
    assert params[7] == "9º ano"
    gravado = json.loads(params[8])
    assert gravado == PROGRAMA


def test_criar_oficial_nao_grava_programa(client):
    _session(client)
    conn, cur = _conn([{"id": 3, "instituicao_id": 8}, {"id": 4, "nome": "Matemática"}])
    with patch("routes.cursos_disciplinas_routes.get_conn", return_value=_Ctx(conn)):
        res = client.post(
            "/api/cursos/3/disciplinas",
            json={"nome": "Matemática", "ementa": "Números"},
        )
    assert res.status_code == 201, res.get_data(as_text=True)
    params = _insert_disciplinas(cur)
    assert params[5] == "Números"
    assert params[6] == "oficial"
    assert params[7] is None
    assert params[8] is None


@pytest.mark.parametrize(
    "payload,trecho",
    [
        (
            {"nome": "Oratória", "tipo_curriculo": "aberto", "programa": PROGRAMA},
            "público",
        ),
        (
            {
                "nome": "Oratória",
                "tipo_curriculo": "aberto",
                "publico": "9º ano",
                "programa": [{"topico": "Voz", "objetivo": ""}],
            },
            "objetivo",
        ),
        (
            {
                "nome": "Oratória",
                "tipo_curriculo": "aberto",
                "publico": "9º ano",
                "programa": [
                    {"topico": "Voz", "objetivo": "Projetar a voz"},
                    {"topico": "voz", "objetivo": "Outro"},
                ],
            },
            "repetidos",
        ),
    ],
)
def test_criar_aberto_400(client, payload, trecho):
    _session(client)
    res = client.post("/api/cursos/3/disciplinas", json=payload)
    assert res.status_code == 400
    assert trecho in (res.get_json() or {}).get("error", "").lower()


def test_conteudo_sugerido_programa_gera_e_cacheia(client):
    _session(client)
    disc = {
        "id": 9,
        "nome": "Oratória",
        "tipo_curriculo": "aberto",
        "publico": "9º ano",
        "programa": PROGRAMA,
    }
    conteudo = {"pontos_chave": ["respirar"], "vocabulario": ["projeção"]}
    chamadas = {"ia": 0}

    def fake_ia(**kwargs):
        chamadas["ia"] += 1
        assert kwargs["fonte"] == "programa"
        assert kwargs["tema"] == "Voz"
        assert kwargs["nivel_turma"] == "9º ano"
        assert kwargs["texto_oficial"] == "Projetar a voz"
        assert kwargs.get("habilidade_codigo", "") in ("", None)
        return conteudo

    cache = {}

    def fake_buscar(key):
        hit = cache.get(key)
        if not hit:
            return None
        return {"conteudo_json": hit["conteudo"], "texto_montado": hit["texto"]}

    def fake_gravar(**kwargs):
        assert kwargs["fonte"] == "programa"
        assert kwargs["habilidade_codigo"] is None
        assert kwargs["nivel_turma"] == "9º ano"
        cache[kwargs["key"]] = {"conteudo": kwargs["conteudo"], "texto": kwargs["texto"]}

    corpo = {
        "fonte": "programa",
        "disciplina_id": 9,
        "tema": "voz",
        "objetivo": "ignorar este objetivo",
        "nivel_turma": "ignorar este público",
        "disciplina": "ignorar este nome",
    }
    conn, _cur = _conn([None])
    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.cursos_disciplinas_routes._get_disciplina_owned", return_value=disc),
        patch("services.roteiro_conteudo_service.buscar_cache", side_effect=fake_buscar),
        patch("services.roteiro_conteudo_service.gerar_conteudo_ia", side_effect=fake_ia),
        patch("services.roteiro_conteudo_service.gravar_cache", side_effect=fake_gravar),
        patch("services.roteiro_conteudo_service.montar_texto", return_value="texto"),
        patch("db.consumir_credito_ia", return_value=2),
        patch("db.get_creditos_ia", return_value=2),
    ):
        primeiro = client.post("/api/daily/conteudo-sugerido", json=corpo)
        segundo = client.post("/api/daily/conteudo-sugerido", json=corpo)
    assert primeiro.status_code == 200, primeiro.get_data(as_text=True)
    p1 = primeiro.get_json()
    assert p1["cached"] is False
    assert p1["ia_called"] is True
    assert p1["fonte"] == "programa"
    assert segundo.status_code == 200
    p2 = segundo.get_json()
    assert p2["cached"] is True
    assert p2["ia_called"] is False
    assert chamadas["ia"] == 1


def test_conteudo_sugerido_topico_fora_do_programa(client):
    _session(client)
    disc = {
        "id": 9,
        "nome": "Oratória",
        "tipo_curriculo": "aberto",
        "publico": "9º ano",
        "programa": PROGRAMA,
    }
    conn, _cur = _conn([None])
    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.cursos_disciplinas_routes._get_disciplina_owned", return_value=disc),
        patch("services.roteiro_conteudo_service.gerar_conteudo_ia") as ia,
    ):
        res = client.post(
            "/api/daily/conteudo-sugerido",
            json={"fonte": "programa", "disciplina_id": 9, "tema": "Plateia"},
        )
    assert res.status_code == 400
    assert "não está no programa" in (res.get_json() or {}).get("error", "")
    ia.assert_not_called()


def test_apresentacao_curso_aberto_usa_objetivo(client):
    _session(client)
    aula = {
        "id": 15,
        "id_clie": 21,
        "turma_nome": "9º ano A",
        "tema_aula": "EF09XX01",
        "ementa_topico": "Postura · Voz",
        "habilidades_bncc": ["EF09XX01"],
        "conteudo_essencial": "",
        "disciplina_id": 9,
        "status": "planejado",
    }
    meta = {
        "disciplina_id": 9,
        "disciplina_nome": "Oratória",
        "curso_nome": "Livre",
        "tipo_curriculo": "aberto",
        "publico": "9º ano",
        "programa": PROGRAMA,
    }
    conn, _cur = _conn([aula, meta])
    with (
        patch("routes.daily_routes.get_conn", return_value=_Ctx(conn)),
        patch("routes.daily_routes._prepare_conn"),
        patch("services.roteiro_conteudo_service.ensure_cache_table", lambda _c: None),
        patch("routes.daily_routes._cache_por_chave", return_value=None),
    ):
        res = client.get("/api/daily/15/conteudo-apresentacao")
    assert res.status_code == 200, res.get_data(as_text=True)
    temas = res.get_json()["temas"]
    assert [t["fonte"] for t in temas] == ["programa", "programa"]
    assert temas[0]["tema"] == "Postura"
    assert temas[0]["texto_oficial"] == "Firmar o corpo"
    assert temas[1]["tema"] == "Voz"
    assert temas[1]["texto_oficial"] == "Projetar a voz"
    assert all(t["codigo"] == "" for t in temas)
    assert res.get_json()["ia_called"] is False
