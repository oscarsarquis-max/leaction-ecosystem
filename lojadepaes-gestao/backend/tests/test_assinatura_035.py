"""GESTAO-035: escolher o plano e abrir o pagamento no Hub."""

import json
import logging
from datetime import timedelta

from app.core.config import get_settings
from app.domain.assinatura import somar_um_mes
from app.domain.auth import agora
from app.models.assinatura import AssinaturaPendente
from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.conftest import SENHA, abrir_sessao, criar_usuario
from tests.test_assinatura_030 import (
    _api_org_gratuita,
    _completar_dados,
    _org,
    _webhook,
)


class _Resposta:
    status = 200

    def __init__(self, corpo: bytes):
        self._corpo = corpo

    def read(self) -> bytes:
        return self._corpo

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _hub(monkeypatch, *, falha: BaseException | None = None, url="https://actionhub.com.br/pagar/1"):
    ajustes = get_settings()
    monkeypatch.setattr(ajustes, "hub_api_url", "https://hub.test")
    monkeypatch.setattr(ajustes, "hub_secret", "segredo-de-teste-do-hub")
    capturado: dict = {}

    def falso(pedido, timeout=30):
        if falha is not None:
            raise falha
        capturado["url"] = pedido.full_url
        capturado["auth"] = pedido.get_header("Authorization")
        capturado["corpo"] = json.loads(pedido.data.decode())
        return _Resposta(json.dumps({"checkout_url": url}).encode())

    monkeypatch.setattr("app.domain.assinatura.urllib.request.urlopen", falso)
    return capturado


def _checkout(api, sku="RECIPES_SITE", recorrente=False):
    return api.c.post(
        "/api/v1/assinatura/checkout",
        json={"sku": sku, "recorrente": recorrente},
        headers=api.h,
    )


def test_checkout_nega_quem_nao_e_dono(client):
    api = _api_org_gratuita(client, "naodono")
    _completar_dados(api)
    criar_usuario("operador@naodono.com", SENHA, "operador", org="naodono")
    from app.main import create_app

    with TestClient(create_app(), base_url="http://testserver") as outro:
        dados = abrir_sessao(outro, "operador@naodono.com")
        resposta = outro.post(
            "/api/v1/assinatura/checkout",
            json={"sku": "RECIPES_INDIVIDUAL", "recorrente": False},
            headers={"X-CSRF-Token": dados["csrf"]},
        )
    assert resposta.status_code == 403
    assert resposta.json()["detail"]["codigo"] == "papel_insuficiente"


def test_checkout_exige_dados_sku_e_recorrente(client, monkeypatch):
    api = _api_org_gratuita(client, "incompleto")
    incompleto = _checkout(api)
    assert incompleto.status_code == 409
    assert incompleto.json()["detail"]["codigo"] == "dados_incompletos"
    assert incompleto.json()["detail"]["mensagem"] == "Complete os dados do estabelecimento para assinar."

    _completar_dados(api)
    sku = _checkout(api, sku="RECIPES_OUTRO")
    assert sku.status_code == 422
    assert sku.json()["detail"]["codigo"] == "sku_invalido"

    ausente = api.c.post(
        "/api/v1/assinatura/checkout",
        json={"sku": "RECIPES_INDIVIDUAL"},
        headers=api.h,
    )
    assert ausente.status_code == 422
    assert ausente.json()["detail"]["codigo"] == "recorrente_obrigatorio"


def test_checkout_feliz_manda_payer_e_recorrente_e_devolve_url(client, db, monkeypatch, caplog):
    api = _api_org_gratuita(client, "feliz")
    _completar_dados(api)
    org = _org(db, "feliz")
    db.refresh(org)
    documento = org.cnpj
    capturado = _hub(monkeypatch)
    with caplog.at_level(logging.DEBUG, logger="gestao.assinatura"):
        resposta = _checkout(api, sku="RECIPES_INDIVIDUAL", recorrente=True)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["url"] == "https://actionhub.com.br/pagar/1"
    corpo = capturado["corpo"]
    assert corpo["app_id"] == "recipo"
    assert corpo["subject_id"] == "dono@feliz.com"
    assert corpo["sku"] == "RECIPES_INDIVIDUAL"
    assert corpo["recorrente"] is True
    assert corpo["return_origin"] == "https://gestao.lojadepaes.com.br"
    assert corpo["return_to"] == "/gestao/plano?pago=1"
    assert corpo["payer"] == {
        "email": "dono@feliz.com",
        "documento_tipo": "cnpj",
        "documento": documento,
    }
    assert capturado["auth"] == "Bearer segredo-de-teste-do-hub"
    assert documento not in caplog.text
    pendente = db.scalar(select(AssinaturaPendente).where(AssinaturaPendente.email == "dono@feliz.com"))
    assert pendente is not None


def test_mesmo_plano_por_periodo_renova_e_recorrente_recusa(client, db, monkeypatch):
    api = _api_org_gratuita(client, "renova")
    _completar_dados(api)
    org = _org(db, "renova")
    db.refresh(org)
    org.plano = "site"
    org.plano_valido_ate = agora() + timedelta(days=12)
    org.recorrente = False
    db.commit()
    _hub(monkeypatch)
    aceito = _checkout(api, sku="RECIPES_SITE", recorrente=False)
    assert aceito.status_code == 200, aceito.text

    org.recorrente = True
    db.commit()
    recusado = _checkout(api, sku="RECIPES_SITE", recorrente=False)
    assert recusado.status_code == 409
    assert recusado.json()["detail"]["codigo"] == "plano_atual"


def test_webhook_grava_recorrente_e_soma_um_mes(client, db):
    api = _api_org_gratuita(client, "periodo")
    _completar_dados(api)
    assert api.get("/assinatura/planos-url").status_code == 200
    org = _org(db, "periodo")
    db.refresh(org)
    org.plano = "individual"
    base = agora() + timedelta(days=10)
    org.plano_valido_ate = base
    org.recorrente = None
    db.commit()
    resposta = _webhook(
        client,
        {
            "subject_id": "dono@periodo.com",
            "sku": "RECIPES_INDIVIDUAL",
            "recorrente": False,
            "valid_until": (agora() + timedelta(days=1)).isoformat(),
            "order_id": "pedido-mes",
        },
        chave="order_pedido-mes_activation",
    )
    assert resposta.status_code == 200, resposta.text
    db.refresh(org)
    assert org.recorrente is False
    assert org.plano_valido_ate == somar_um_mes(base)
    corpo = api.get("/assinatura").json()
    assert corpo["recorrente"] is False

    org.plano = "gratuito"
    org.plano_valido_ate = None
    org.recorrente = None
    db.commit()
    assert api.get("/assinatura/planos-url").status_code == 200
    ativo = _webhook(
        client,
        {
            "subject_id": "dono@periodo.com",
            "sku": "RECIPES_REDE",
            "recorrente": True,
            "valid_until": (agora() + timedelta(days=30)).isoformat(),
            "order_id": "pedido-auto",
        },
        chave="order_pedido-auto_activation",
    )
    assert ativo.status_code == 200, ativo.text
    db.refresh(org)
    assert org.plano == "rede" and org.recorrente is True
    assert api.get("/assinatura").json()["recorrente"] is True


def test_hub_fora_do_ar_devolve_502_sem_cobranca(client, monkeypatch):
    import urllib.error

    api = _api_org_gratuita(client, "fora")
    _completar_dados(api)
    _hub(monkeypatch, falha=urllib.error.URLError("sem rede"))
    resposta = _checkout(api)
    assert resposta.status_code == 502
    assert resposta.json()["detail"] == {
        "codigo": "hub_indisponivel",
        "mensagem": "Não foi possível abrir o pagamento agora. Nenhuma cobrança foi feita.",
    }
