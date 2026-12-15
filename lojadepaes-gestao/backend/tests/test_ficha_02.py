"""FICHA-02: contrato da tela, variação de porções e custo exato no gabarito."""

import json
from decimal import Decimal

from sqlalchemy.orm import Session

from app.db.session import get_loja_engine
from app.domain.gabarito import comparar, montar
from app.models.custos import ParametrosCusto
from app.models.organizacao import Organizacao
from sqlalchemy import select

from tests.conftest import entrar
from tests.test_estoque import Api, farinha
from tests.test_ficha_01 import _centavos, _dec, _igual, _ligar
from tests.test_receitas import _produto, _put


def _pao(api: Api) -> dict:
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    agua_id = api.ingrediente("Água", "g", "Líquidos")
    sal_id = api.ingrediente("Sal", "g", "Sal e temperos")
    assert api.entrada([farinha()]).status_code == 201
    pao = _produto(api, "Pão rústico")
    assert (
        _put(
            api,
            pao["id"],
            linhas=[
                {"ingrediente_id": farinha_id, "quantidade": 500, "unidade": "g"},
                {"ingrediente_id": agua_id, "quantidade": 350, "unidade": "g"},
                {"ingrediente_id": sal_id, "quantidade": 10, "unidade": "g"},
            ],
            modo_fazer=["Misturar", "Assar"],
        ).status_code
        == 200
    )
    assert api.post(f"/receitas/{pao['id']}/publicar", {"confirmar_sem_fermento": True}).status_code == 200
    return pao


def test_variacao_de_porcoes_repete_o_dia_e_o_fator(client):
    api = Api(client, entrar(client, "padeiro", "dono"))
    pao = _pao(api)
    _ligar("loja")
    base = api.get(f"/fichas/{pao['id']}").json()
    pecas = base["rendimento"]["pecas"]
    assert pecas and pecas > 0

    igual = api.get(f"/fichas/{pao['id']}", pecas=pecas)
    assert igual.status_code == 200, igual.text
    escala = igual.json()["escala"]
    assert escala["pedido"] == {"pecas": pecas}
    assert escala["custo_unidade"] == base["custos_unidade"]["total"]
    if escala["modo"] == "proporcional":
        assert escala["fator"] == "1"
        assert escala["massa_necessaria_g"] is None
        _igual(escala["massa_total_g"], base["rendimento"]["massa_total_g"])
        _igual(escala["custo_ingredientes"], base["totais"]["custo_ingredientes"])
        for linha, nova in zip(base["linhas"], escala["linhas"], strict=True):
            assert nova["ingrediente_id"] == linha["ingrediente_id"]
            assert nova["peso_bruto"] == linha["peso_bruto"]
            assert nova["peso_liquido"] == linha["peso_liquido"]
            assert nova["custo"] == linha["custo"]
    else:
        from app.domain.perdas import massa_necessaria

        receita = api.get(f"/receitas/{pao['id']}").json()
        perdas = receita["perdas"]
        necessaria = massa_necessaria(
            int(pecas),
            Decimal(str(perdas["peso_final_g"])),
            Decimal(str(perdas["coccao"]["percentual"])),
            Decimal(str(perdas["processo"]["percentual"])),
        )
        assert Decimal(escala["massa_total_g"]) == necessaria
        assert Decimal(escala["massa_necessaria_g"]) == necessaria

    pedido = format(Decimal(pecas) * Decimal("2.4"), "f").rstrip("0").rstrip(".")
    dobro = api.get(f"/fichas/{pao['id']}", pecas=pedido)
    assert dobro.status_code == 200, dobro.text
    fator = Decimal(dobro.json()["escala"]["fator"])
    assert fator == Decimal("2.4")
    assert Decimal(dobro.json()["escala"]["custo_unidade"]) == Decimal(base["custos_unidade"]["total"])
    for linha, nova in zip(base["linhas"], dobro.json()["escala"]["linhas"], strict=True):
        assert Decimal(nova["peso_bruto"]) == Decimal(linha["peso_bruto"]) * fator
        assert Decimal(nova["peso_liquido"]) == Decimal(linha["peso_liquido"]) * fator
        if linha["custo"] is None:
            assert nova["custo"] is None
        else:
            assert Decimal(nova["custo"]) == Decimal(linha["custo"]) * fator
    assert Decimal(dobro.json()["escala"]["massa_total_g"]) == Decimal(base["rendimento"]["massa_total_g"]) * fator
    assert Decimal(dobro.json()["escala"]["custo_ingredientes"]) == Decimal(base["totais"]["custo_ingredientes"]) * fator
    assert api.get(f"/receitas/{pao['id']}").json()["linhas"][0]["quantidade"] == 500

    for params in (
        {"pecas": "0"},
        {"pecas": "-1"},
        {"pecas": "abc"},
        {"massa_g": "0"},
        {"pecas": "2", "massa_g": "10"},
    ):
        resposta = api.get(f"/fichas/{pao['id']}", **params)
        assert resposta.status_code == 422, params


def test_gabarito_compara_o_custo_sem_arredondar(client, db):
    api = Api(client, entrar(client, "demo-dona", "dono", org="demo", fonte_loja=False))
    pao = _pao(api)
    org = db.scalar(select(Organizacao).where(Organizacao.nome_curto == "demo"))
    db.add(ParametrosCusto(organizacao_id=org.id))
    db.flush()
    with Session(get_loja_engine()) as loja:
        foto = montar(db, loja)
    produto = next(item for item in foto["organizacoes"]["demo"]["produtos"] if item["produto_id"] == pao["id"])
    assert isinstance(produto["custo_variavel_exato"], str)
    assert isinstance(produto["custo_total_exato"], str)
    assert _centavos(produto["custo_variavel_exato"]) == _dec(produto["custo_variavel"])
    assert _centavos(produto["custo_total_exato"]) == _dec(produto["custo_total"])
    alterado = json.loads(json.dumps(foto))
    copia = next(item for item in alterado["organizacoes"]["demo"]["produtos"] if item["produto_id"] == pao["id"])
    copia["custo_total_exato"] = "9.999"
    caminhos = comparar(foto, alterado)
    assert any(caminho.endswith("custo_total_exato") for caminho in caminhos)
    db.rollback()
