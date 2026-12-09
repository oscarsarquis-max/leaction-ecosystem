"""SPG1: POST /api/tracking/enviar do LePain. Sempre 204."""

import uuid

from fastapi.testclient import TestClient

from app import tracking
from app.main import app

SESSAO = str(uuid.uuid4())


def test_tipo_fora_da_lista_e_ignorado(monkeypatch):
    chamados: list[dict] = []
    monkeypatch.setattr(tracking, "encaminhar", lambda **kw: chamados.append(kw) or True)
    cliente = TestClient(app)
    resposta = cliente.post(
        "/api/tracking/enviar",
        json={"id_sessao": SESSAO, "tipo_evento": "clique"},
    )
    assert resposta.status_code == 204
    assert chamados == []


def test_dado_pessoal_e_descartado_e_o_resto_segue(monkeypatch):
    chamados: list[dict] = []
    monkeypatch.setattr(tracking, "encaminhar", lambda **kw: chamados.append(kw) or True)
    cliente = TestClient(app)
    resposta = cliente.post(
        "/api/tracking/enviar",
        json={
            "id_sessao": SESSAO,
            "tipo_evento": "pageview",
            "url_pagina": "/pt",
            "dados": {
                "rotulo": "Right Now",
                "item": "ana@padaria.com",
                "secao": "11999999999",
                "nome": "Ana",
            },
        },
    )
    assert resposta.status_code == 204
    assert len(chamados) == 1
    assert chamados[0]["dados"] == {"rotulo": "Right Now"}


def test_corpo_invalido_ainda_responde_204():
    cliente = TestClient(app)
    resposta = cliente.post(
        "/api/tracking/enviar",
        content="nao-json",
        headers={"Content-Type": "application/json"},
    )
    assert resposta.status_code == 204


def test_encaminhar_usa_origem_lepain(monkeypatch):
    capturado: dict = {}

    class _Resposta:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def falso_urlopen(pedido, timeout=None):
        capturado["corpo"] = __import__("json").loads(pedido.data.decode("utf-8"))
        return _Resposta()

    monkeypatch.setattr(tracking.urllib.request, "urlopen", falso_urlopen)
    monkeypatch.setenv("CRM_TRACKING_SECRET", "segredo-teste")
    ok = tracking.encaminhar(
        id_sessao=SESSAO,
        tipo_evento="rn_quero",
        url_pagina="/pt/right-now",
        ip="203.0.113.8",
        user_agent="teste",
        dados={"item": "massa"},
    )
    assert ok is True
    assert capturado["corpo"]["sistema_origem"] == "lepain"
    assert capturado["corpo"]["tipo_evento"] == "rn_quero"
    assert capturado["corpo"]["dados"] == {"item": "massa"}
