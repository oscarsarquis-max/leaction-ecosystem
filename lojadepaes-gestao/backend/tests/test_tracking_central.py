"""SPG1: POST /api/v1/tracking/central — Central do Padeiro, sempre 204."""

import json
import uuid

from app.core.config import get_settings
from app.domain import tracking

SESSAO = str(uuid.uuid4())
ORIGEM = "https://centraldopadeiro.com.br"


def _post(client, corpo, **kw):
    return client.post("/api/v1/tracking/central", json=corpo, **kw)


def test_tipo_fora_da_lista_e_ignorado(client, monkeypatch):
    chamados: list[dict] = []
    monkeypatch.setattr(tracking, "encaminhar", lambda settings, **kw: chamados.append(kw) or True)
    resposta = _post(client, {"id_sessao": SESSAO, "tipo_evento": "cadastro_concluir"})
    assert resposta.status_code == 204
    assert chamados == []


def test_dado_pessoal_e_descartado(client, monkeypatch):
    chamados: list[dict] = []
    monkeypatch.setattr(tracking, "encaminhar", lambda settings, **kw: chamados.append(kw) or True)
    resposta = _post(
        client,
        {
            "id_sessao": SESSAO,
            "tipo_evento": "gigio_perguntar",
            "dados": {
                "pergunta": "padaria",
                "rotulo": "ana@padaria.com",
                "secao": "11999999999",
                "nome": "Ana",
            },
        },
    )
    assert resposta.status_code == 204
    assert len(chamados) == 1
    assert chamados[0]["sistema"] == "centraldopadeiro"
    assert chamados[0]["dados"] == {"pergunta": "padaria"}


def test_corpo_invalido_ainda_responde_204(client):
    resposta = client.post(
        "/api/v1/tracking/central",
        content="nao-json",
        headers={"Content-Type": "application/json"},
    )
    assert resposta.status_code == 204


def test_cors_so_da_central(client, monkeypatch):
    monkeypatch.setattr(tracking, "encaminhar", lambda settings, **kw: True)
    headers = {"Origin": ORIGEM, "Access-Control-Request-Method": "POST"}
    opcoes = client.options("/api/v1/tracking/central", headers=headers)
    assert opcoes.status_code == 204
    assert opcoes.headers["access-control-allow-origin"] == ORIGEM
    assert "POST" in opcoes.headers["access-control-allow-methods"]

    www = client.post(
        "/api/v1/tracking/central",
        json={"id_sessao": SESSAO, "tipo_evento": "pageview"},
        headers={"Origin": "https://www.centraldopadeiro.com.br"},
    )
    assert www.status_code == 204
    assert www.headers["access-control-allow-origin"] == "https://www.centraldopadeiro.com.br"

    outro = client.post(
        "/api/v1/tracking/central",
        json={"id_sessao": SESSAO, "tipo_evento": "pageview"},
        headers={"Origin": "https://exemplo.invalid"},
    )
    assert outro.status_code == 204
    assert "access-control-allow-origin" not in outro.headers

    recipes = client.post(
        "/api/v1/tracking/enviar",
        json={"id_sessao": SESSAO, "tipo_evento": "pageview"},
        headers={"Origin": ORIGEM},
    )
    assert recipes.status_code == 204
    assert "access-control-allow-origin" not in recipes.headers


def test_encaminhar_central_marca_a_origem(monkeypatch):
    capturado: dict = {}

    class _Resposta:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def falso_urlopen(pedido, timeout=None):
        capturado["corpo"] = json.loads(pedido.data.decode("utf-8"))
        return _Resposta()

    monkeypatch.setattr(tracking.urllib.request, "urlopen", falso_urlopen)
    monkeypatch.setattr(get_settings(), "crm_tracking_secret", "segredo-teste")
    ok = tracking.encaminhar(
        get_settings(),
        id_sessao=SESSAO,
        tipo_evento="cta_loja",
        url_pagina="/",
        ip="203.0.113.7",
        user_agent="teste",
        dados={"rotulo": "Loja"},
        sistema=tracking.SISTEMA_CENTRAL,
    )
    assert ok is True
    assert capturado["corpo"]["sistema_origem"] == "centraldopadeiro"
    assert capturado["corpo"]["dados"] == {"rotulo": "Loja"}
