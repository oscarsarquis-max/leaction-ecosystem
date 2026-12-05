"""GESTAO-036: planos, preços e limites vêm do catálogo do Hub."""

import json
import urllib.error
from datetime import timedelta

import pytest
from app.core.config import get_settings
from app.domain import planos_hub as catalogo
from app.domain.assinatura import limites_do_plano
from app.domain.auth import agora

from tests.test_assinatura_030 import _api_org_gratuita, _completar_dados, _org, _webhook
from tests.test_assinatura_035 import _checkout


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


def _hub_publico():
    return {
        "plans": [
            {
                "sku": "RECIPES_REDE",
                "name": "Rede",
                "price": 329,
                "features": ["Sem limite de receitas"],
                "meta_json": {
                    "display_order": 3,
                    "recommended": False,
                    "vendavel": True,
                    "permite_mensal_avulso": True,
                    "permite_recorrencia": True,
                    "destaque_texto": "Não entra",
                    "direitos": {
                        "nivel": "rede",
                        "receitas": None,
                        "usuarios": None,
                        "unidades": None,
                    },
                },
            },
            {
                "sku": "RECIPES_GRATUITO",
                "name": "Gratuito",
                "price": 0,
                "features": ["Até 5 receitas", "1 usuário"],
                "meta_json": {
                    "display_order": 0,
                    "recommended": False,
                    "vendavel": False,
                    "permite_mensal_avulso": False,
                    "permite_recorrencia": False,
                    "direitos": {"nivel": "gratuito", "receitas": 5, "usuarios": 1, "unidades": 1},
                },
            },
            {
                "sku": "RECIPES_ATELIER",
                "name": "Atelier",
                "price": 49.9,
                "features": ["Oficina"],
                "meta_json": {
                    "display_order": 1,
                    "recommended": True,
                    "vendavel": True,
                    "permite_mensal_avulso": True,
                    "permite_recorrencia": False,
                    "destaque_texto": "Para equipes",
                    "direitos": {
                        "nivel": "atelier",
                        "receitas": "",
                        "usuarios": 3,
                        "unidades": 2,
                    },
                },
            },
            {
                "sku": "RECIPES_EXTRA",
                "name": "Extra",
                "price": 10,
                "features": [],
                "meta_json": {"display_order": 2, "direitos": {"receitas": 0}},
            },
        ]
    }


def test_mapeamento_respeita_ordem_nulo_destaque_e_venda():
    planos = catalogo.mapear_catalogo(_hub_publico())
    assert [plano["id"] for plano in planos] == ["gratuito", "atelier", "extra", "rede"]
    rede = planos[3]
    assert rede["receitas"] is None and rede["usuarios"] is None and rede["unidades"] is None
    assert rede["destaque"] is None and rede["vendavel"] is True
    atelier = planos[1]
    assert atelier["itens"] == ["Oficina"]
    assert atelier["destaque"] == "Para equipes"
    assert atelier["receitas"] is None and atelier["usuarios"] == 3
    assert atelier["permite_recorrencia"] is False and atelier["permite_mensal_avulso"] is True
    assert planos[0]["vendavel"] is False
    assert planos[2]["id"] == "extra" and planos[2]["vendavel"] is True
    assert planos[2]["receitas"] == 0


def test_cache_e_ultima_copia(monkeypatch, tmp_path):
    caminho = tmp_path / "catalogo.json"
    ajustes = get_settings()
    monkeypatch.setattr(ajustes, "catalogo_cache_path", str(caminho))
    monkeypatch.setattr(ajustes, "hub_api_url", "https://hub.test")
    monkeypatch.setattr(ajustes, "catalogo_cache_segundos", 300)
    catalogo.esquecer()
    chamadas = {"n": 0}

    def falso(pedido, timeout=8):
        chamadas["n"] += 1
        if chamadas["n"] > 1:
            raise urllib.error.URLError("sem rede")
        return _Resposta(json.dumps(_hub_publico()).encode())

    monkeypatch.setattr("app.domain.planos_hub.urllib.request.urlopen", falso)
    primeiro = catalogo.listar_planos()
    assert [plano["id"] for plano in primeiro] == ["gratuito", "atelier", "extra", "rede"]
    assert caminho.is_file()
    segundo = catalogo.listar_planos()
    assert chamadas["n"] == 1 and [plano["id"] for plano in segundo] == ["gratuito", "atelier", "extra", "rede"]

    catalogo.esquecer()
    terceiro = catalogo.listar_planos()
    assert chamadas["n"] == 2
    assert [plano["nome"] for plano in terceiro] == ["Gratuito", "Atelier", "Extra", "Rede"]

    caminho.unlink()
    catalogo.esquecer()
    with pytest.raises(catalogo.CatalogoIndisponivel):
        catalogo.listar_planos()


def test_get_planos_publico_e_503_sem_copia(client, monkeypatch, tmp_path):
    resposta = client.get("/api/v1/planos")
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert [plano["id"] for plano in corpo] == ["gratuito", "individual", "site", "rede"]
    assert corpo[0]["vendavel"] is False and corpo[2]["destaque"] == "Para equipes"
    assert corpo[3]["receitas"] is None

    ajustes = get_settings()
    monkeypatch.setattr(ajustes, "catalogo_cache_path", str(tmp_path / "vazio.json"))
    monkeypatch.setattr(ajustes, "hub_api_url", "https://hub.test")
    catalogo.esquecer()

    def falha(pedido, timeout=8):
        raise urllib.error.URLError("sem rede")

    monkeypatch.setattr("app.domain.planos_hub.urllib.request.urlopen", falha)
    indisponivel = client.get("/api/v1/planos")
    assert indisponivel.status_code == 503
    assert indisponivel.json()["detail"] == {
        "codigo": "catalogo_indisponivel",
        "mensagem": "Os planos estão indisponíveis agora.",
    }


def test_limites_do_gratuito_de_um_plano_novo_e_da_casa(monkeypatch, tmp_path):
    caminho = tmp_path / "catalogo.json"
    caminho.write_text(
        json.dumps(
            {
                "planos": [
                    {
                        "id": "gratuito",
                        "sku": "RECIPES_GRATUITO",
                        "receitas": 5,
                        "usuarios": 1,
                        "unidades": 1,
                    },
                    {
                        "id": "atelier",
                        "sku": "RECIPES_ATELIER",
                        "receitas": None,
                        "usuarios": 8,
                        "unidades": 2,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    ajustes = get_settings()
    monkeypatch.setattr(ajustes, "catalogo_cache_path", str(caminho))
    monkeypatch.setattr(ajustes, "hub_api_url", "")
    catalogo.esquecer()
    assert limites_do_plano("gratuito") == {"receitas": 5, "usuarios": 1, "unidades": 1}
    assert limites_do_plano("atelier") == {"receitas": None, "usuarios": 8, "unidades": 2}
    caminho.unlink()
    catalogo.esquecer()
    assert limites_do_plano("casa") == {"receitas": None, "usuarios": None, "unidades": None}


def test_checkout_recusa_sku_nao_vendavel_e_forma(client, monkeypatch, tmp_path):
    caminho = tmp_path / "catalogo.json"
    caminho.write_text(
        json.dumps(
            {
                "planos": [
                    {
                        "id": "gratuito",
                        "sku": "RECIPES_GRATUITO",
                        "nome": "Gratuito",
                        "preco": 0,
                        "receitas": 5,
                        "usuarios": 1,
                        "unidades": 1,
                        "itens": [],
                        "destaque": None,
                        "vendavel": False,
                        "permite_mensal_avulso": False,
                        "permite_recorrencia": False,
                    },
                    {
                        "id": "atelier",
                        "sku": "RECIPES_ATELIER",
                        "nome": "Atelier",
                        "preco": 49.9,
                        "receitas": None,
                        "usuarios": 3,
                        "unidades": 1,
                        "itens": [],
                        "destaque": None,
                        "vendavel": True,
                        "permite_mensal_avulso": True,
                        "permite_recorrencia": False,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    ajustes = get_settings()
    monkeypatch.setattr(ajustes, "catalogo_cache_path", str(caminho))
    monkeypatch.setattr(ajustes, "hub_api_url", "")
    catalogo.esquecer()
    api = _api_org_gratuita(client, "recusa036")
    _completar_dados(api)
    gratis = _checkout(api, sku="RECIPES_GRATUITO", recorrente=False)
    assert gratis.status_code == 422
    assert gratis.json()["detail"]["codigo"] == "sku_invalido"
    outro = _checkout(api, sku="RECIPES_OUTRO", recorrente=False)
    assert outro.status_code == 422
    assert outro.json()["detail"]["codigo"] == "sku_invalido"
    forma = _checkout(api, sku="RECIPES_ATELIER", recorrente=True)
    assert forma.status_code == 422
    assert forma.json()["detail"]["codigo"] == "forma_nao_aceita"


def test_webhook_aceita_nivel_novo(client, db, monkeypatch, tmp_path):
    caminho = tmp_path / "catalogo.json"
    caminho.write_text(
        json.dumps(
            {
                "planos": [
                    {
                        "id": "atelier",
                        "sku": "RECIPES_ATELIER",
                        "nome": "Atelier",
                        "preco": 49.9,
                        "receitas": 40,
                        "usuarios": 3,
                        "unidades": 1,
                        "itens": ["Oficina"],
                        "destaque": None,
                        "vendavel": True,
                        "permite_mensal_avulso": True,
                        "permite_recorrencia": True,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    ajustes = get_settings()
    monkeypatch.setattr(ajustes, "catalogo_cache_path", str(caminho))
    monkeypatch.setattr(ajustes, "hub_api_url", "")
    catalogo.esquecer()
    _api_org_gratuita(client, "nivel036")
    resposta = _webhook(
        client,
        {
            "subject_id": "dono@nivel036.com",
            "nivel": "atelier",
            "sku": "RECIPES_ATELIER",
            "recorrente": True,
            "valid_until": (agora() + timedelta(days=30)).isoformat(),
        },
        chave="order_atelier_activation",
    )
    assert resposta.status_code == 200, resposta.text
    org = _org(db, "nivel036")
    db.refresh(org)
    assert org.plano == "atelier" and org.recorrente is True
