"""GESTAO-031: `POST /api/v1/tracking/enviar` — repasse ao Sponge do Hub (`recipes`)."""

import json
import uuid

from app.core.config import get_settings
from app.domain import tracking

SESSAO = str(uuid.uuid4())


def _post(client, corpo, **kw):
    return client.post("/api/v1/tracking/enviar", json=corpo, **kw)


def test_evento_valido_e_repassado(client, monkeypatch):
    recebidos: list[dict] = []
    monkeypatch.setattr(
        tracking, "encaminhar", lambda settings, **kw: recebidos.append(kw) or True
    )
    resposta = _post(
        client,
        {"id_sessao": SESSAO, "tipo_evento": "pageview", "url_pagina": "/entrar"},
    )
    assert resposta.status_code == 204
    assert len(recebidos) == 1
    assert recebidos[0]["tipo_evento"] == "pageview"
    assert recebidos[0]["id_sessao"] == SESSAO


class _RespostaFalsa:
    status = 201

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_encaminhar_monta_o_corpo_do_sponge(monkeypatch):
    capturado: dict = {}

    def falso_urlopen(pedido, timeout=None):
        capturado["url"] = pedido.full_url
        capturado["corpo"] = json.loads(pedido.data.decode("utf-8"))
        capturado["headers"] = dict(pedido.headers)
        return _RespostaFalsa()

    monkeypatch.setattr(tracking.urllib.request, "urlopen", falso_urlopen)
    monkeypatch.setattr(get_settings(), "crm_tracking_secret", "segredo-teste")
    aceito = tracking.encaminhar(
        get_settings(),
        id_sessao=SESSAO,
        tipo_evento="checkout_iniciar",
        url_pagina="/plano",
        ip="1.2.3.4",
        user_agent="teste",
        dados={"plano": "site"},
    )
    assert aceito is True
    corpo = capturado["corpo"]
    assert corpo["sistema_origem"] == "recipes"
    assert corpo["tipo_evento"] == "checkout_iniciar"
    assert corpo["id_sessao"] == SESSAO
    assert corpo["ip_real"] == "1.2.3.4"
    assert corpo["dados"] == {"plano": "site"}
    assert "instituicao_id" not in corpo
    assert "instituicao_nome" not in corpo
    assert "id_usuario" not in corpo
    assert capturado["url"].endswith("/api/crm/tracking/receber")
    assert capturado["headers"].get("X-crm-secret") == "segredo-teste"


def test_hub_fora_do_ar_nao_derruba_nada(client, monkeypatch):
    monkeypatch.setattr(tracking, "encaminhar", lambda settings, **kw: False)
    resposta = _post(
        client,
        {
            "id_sessao": SESSAO,
            "tipo_evento": "cadastro_concluir",
            "dados": {"plano": "gratuito"},
        },
    )
    assert resposta.status_code == 204


def test_encaminhar_com_hub_morto_devolve_false(monkeypatch):
    monkeypatch.setattr(
        get_settings(), "hub_tracking_url", "http://127.0.0.1:59998/receber"
    )
    aceito = tracking.encaminhar(
        get_settings(),
        id_sessao=SESSAO,
        tipo_evento="pageview",
        url_pagina="/",
        ip="testclient",
        user_agent="teste",
        dados=None,
    )
    assert aceito is False


def test_evento_invalido_nao_repassa(client, monkeypatch):
    chamados: list[dict] = []
    monkeypatch.setattr(
        tracking, "encaminhar", lambda settings, **kw: chamados.append(kw) or True
    )
    assert (
        _post(client, {"id_sessao": SESSAO, "tipo_evento": "clique"}).status_code == 204
    )
    assert (
        _post(client, {"id_sessao": "nao-e-uuid", "tipo_evento": "pageview"}).status_code
        == 204
    )
    assert chamados == []


def test_limite_por_ip_segura_o_repasse(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "tracking_max_por_ip_minuto", 2)
    chamados: list[dict] = []
    monkeypatch.setattr(
        tracking, "encaminhar", lambda settings, **kw: chamados.append(kw) or True
    )
    cabecalhos = {"X-Forwarded-For": "203.0.113.9"}
    for _ in range(3):
        resposta = _post(
            client,
            {"id_sessao": SESSAO, "tipo_evento": "pageview"},
            headers=cabecalhos,
        )
        assert resposta.status_code == 204
    assert len(chamados) == 2


def test_sem_sessao_nao_manda_padaria_nem_pessoa(client, monkeypatch):
    recebidos: list[dict] = []
    monkeypatch.setattr(
        tracking, "encaminhar", lambda settings, **kw: recebidos.append(kw) or True
    )
    resposta = _post(
        client,
        {"id_sessao": SESSAO, "tipo_evento": "pageview", "url_pagina": "/cadastro"},
    )
    assert resposta.status_code == 204
    assert recebidos[0]["instituicao_id"] is None
    assert recebidos[0]["instituicao_nome"] is None
    assert recebidos[0]["id_usuario"] is None


def test_sessao_com_padaria_aberta_manda_org_e_uuid(client, monkeypatch):
    from tests.conftest import entrar

    entrar(
        client,
        "padeiro-spg2@example.com",
        org="padaria-spg2",
        nome="Pessoa Que Nao Viaja",
    )
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.db.session import get_engine
    from app.models.usuarios import Usuario

    with Session(get_engine()) as db:
        usuario = db.scalar(
            select(Usuario).where(Usuario.usuario == "padeiro-spg2@example.com")
        )
        usuario_id = str(usuario.id)
    recebidos: list[dict] = []
    monkeypatch.setattr(
        tracking, "encaminhar", lambda settings, **kw: recebidos.append(kw) or True
    )
    resposta = _post(
        client,
        {"id_sessao": SESSAO, "tipo_evento": "tela_receitas", "url_pagina": "/receitas"},
    )
    assert resposta.status_code == 204
    enviado = recebidos[0]
    assert enviado["instituicao_nome"] == "Org padaria-spg2"
    assert enviado["instituicao_id"]
    assert enviado["id_usuario"] == usuario_id
    texto = json.dumps(enviado)
    assert "Pessoa Que Nao Viaja" not in texto
    assert "padeiro-spg2@example.com" not in texto
    assert "@" not in enviado["id_usuario"]


def test_sessao_sem_padaria_aberta_fica_como_hoje(client, monkeypatch):
    from tests.conftest import SENHA, abrir_sessao, criar_usuario

    criar_usuario(
        "sozinho-spg2@example.com",
        SENHA,
        org=None,
        admin_plataforma=True,
        nome="Admin Sem Padaria",
    )
    abrir_sessao(client, "sozinho-spg2@example.com")
    recebidos: list[dict] = []
    monkeypatch.setattr(
        tracking, "encaminhar", lambda settings, **kw: recebidos.append(kw) or True
    )
    resposta = _post(client, {"id_sessao": SESSAO, "tipo_evento": "pageview"})
    assert resposta.status_code == 204
    assert recebidos[0]["instituicao_id"] is None
    assert recebidos[0]["id_usuario"] is None
    assert "Admin Sem Padaria" not in json.dumps(recebidos[0])
