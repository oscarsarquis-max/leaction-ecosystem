"""FICHA-06: kit e lista de itens no Decimal exato. O centavo fica só no fim de /custos."""

from decimal import Decimal

import pytest
from app.domain.custos_preco import _dinheiro

from tests.conftest import entrar
from tests.test_estoque import Api, farinha
from tests.test_ficha_04 import _custo, _ligar_ficha, _publicar
from tests.test_receitas import _produto, _put


@pytest.fixture()
def api(client):
    return Api(client, entrar(client, "padeiro", "dono"))


def test_kit_fecha_casa_a_casa_e_o_preco_manual_enche_resultado(api):
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    assert api.entrada([farinha(custo=1, quantidade=10, unidade="kg")]).status_code == 201
    pao = _produto(api, "Pão francês")
    assert _put(
        api,
        pao["id"],
        linhas=[{"ingrediente_id": farinha_id, "quantidade": 1000, "unidade": "g"}],
        rendimento_quantidade=1,
        rendimento_unidade="un",
    ).status_code == 200
    assert _publicar(api, pao["id"]).status_code == 200
    assert api.c.put(
        "/api/v1/custos/parametros",
        json={"massa_mensal_kg": "27.815", "regra": None},
        headers=api.h,
    ).status_code == 200
    assert api.post("/custos/fixos", {"nome": "Aluguel", "valor_mensal": "1.00"}).status_code == 200

    _ligar_ficha()
    ficha_pao = api.get(f"/fichas/{pao['id']}").json()
    total_peca = Decimal(ficha_pao["custos_unidade"]["total"])
    assert str(total_peca).startswith("1.035951")
    assert Decimal(ficha_pao["custos_unidade"]["ingredientes"]) + Decimal(
        ficha_pao["custos_unidade"]["fixo_rateado"]
    ) == total_peca
    custos_pao = _custo(api, pao["id"])
    assert _dinheiro(total_peca) == Decimal(str(custos_pao["custo_total"]))
    custos_antes = api.get("/custos").json()

    kit = api.c.post(
        "/api/v1/kits",
        json={"nome": "Kit dois pães", "itens": [{"item_id": pao["id"], "quantidade": "2"}]},
        headers=api.h,
    )
    assert kit.status_code == 201, kit.text
    corpo = kit.json()
    peca = corpo["composicao"][0]
    assert peca["custo_unidade"] == ficha_pao["custos_unidade"]["total"]
    assert Decimal(peca["quantidade"]) * Decimal(peca["custo_unidade"]) == Decimal(peca["custo"])
    assert str(Decimal(peca["custo_unidade"])).startswith("1.035951")
    custos = corpo["custos_unidade"]
    soma = sum(Decimal(item["custo"]) for item in corpo["composicao"])
    assert Decimal(custos["total"]) == soma + Decimal(custos["embalagem"]) + Decimal(custos["outros"])
    assert Decimal(custos["ingredientes"]) == Decimal("2") * Decimal(ficha_pao["custos_unidade"]["ingredientes"])
    assert Decimal(custos["fixo_rateado"]) == Decimal("2") * Decimal(ficha_pao["custos_unidade"]["fixo_rateado"])
    assert "." in peca["custo_unidade"] and len(peca["custo_unidade"].split(".")[1]) > 2

    linha_kit = _custo(api, corpo["id"])
    assert _dinheiro(Decimal(custos["total"])) == Decimal(str(linha_kit["custo_total"]))
    depois = {item["produto_id"]: item for item in api.get("/custos").json()["produtos"]}
    for item in custos_antes["produtos"]:
        assert depois[item["produto_id"]] == item

    preco = api.c.put(
        f"/api/v1/custos/produtos/{corpo['id']}/preco",
        json={"preco": "39.90"},
        headers=api.h,
    )
    assert preco.status_code == 200, preco.text
    revenda = api.c.put(
        f"/api/v1/custos/produtos/{corpo['id']}/preco-revenda",
        json={"preco": "30.00"},
        headers=api.h,
    )
    assert revenda.status_code == 200, revenda.text
    ficha = api.get(f"/fichas/{corpo['id']}").json()
    balcao = ficha["precos"]["balcao"]
    assert Decimal(balcao["praticado"]) == Decimal("39.90")
    assert balcao["praticado_origem"] == "manual"
    total = Decimal(ficha["custos_unidade"]["total"])
    resultado = Decimal("39.90") - total
    assert Decimal(balcao["resultado"]) == resultado
    assert Decimal(balcao["margem_real"]) == resultado / Decimal("39.90") * Decimal(100)
    canal = ficha["precos"]["revenda"]
    resultado_revenda = Decimal("30.00") - total
    assert Decimal(canal["praticado"]) == Decimal("30.00")
    assert Decimal(canal["resultado"]) == resultado_revenda
    assert Decimal(canal["margem_real"]) == resultado_revenda / Decimal("30") * Decimal(100)

    lista = api.get("/fichas").json()["fichas"]
    resumo = next(item for item in lista if item["produto_id"] == pao["id"])
    item = next(entrada for entrada in api.get("/itens").json()["itens"] if entrada["id"] == pao["id"])
    assert item["custo"]["valor"] == ficha_pao["custos_unidade"]["total"]
    assert item["custo"]["por"] == "peca"
    assert Decimal(resumo["custo_unidade"]) == _dinheiro(Decimal(item["custo"]["valor"]))
    kit_item = next(entrada for entrada in api.get("/itens").json()["itens"] if entrada["id"] == corpo["id"])
    assert kit_item["custo"]["valor"] == ficha["custos_unidade"]["total"]
    assert kit_item["custo"]["por"] == "kit"
    # RECIPO-12: a lista mostra o preço informado (praticado), não o sugerido
    assert Decimal(kit_item["preco_balcao"]) == Decimal("39.90")


def test_preparo_na_lista_sai_por_kg(api):
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    assert api.entrada([farinha(custo=4, quantidade=10, unidade="kg")]).status_code == 201
    massa = _produto(api, "Massa de teste", uso_venda=False, uso_componente=True, unidade_venda="kg")
    assert _put(
        api,
        massa["id"],
        linhas=[{"ingrediente_id": farinha_id, "quantidade": 1000, "unidade": "g"}],
        rendimento_quantidade=1000,
        rendimento_unidade="g",
    ).status_code == 200
    assert _publicar(api, massa["id"]).status_code == 200
    _ligar_ficha()
    ficha = api.get(f"/fichas/{massa['id']}").json()
    item = next(entrada for entrada in api.get("/itens").json()["itens"] if entrada["id"] == massa["id"])
    assert item["tipo"] == "preparo"
    assert item["custo"]["por"] == "kg"
    assert item["custo"]["valor"] == ficha["custos_unidade"]["total"]
