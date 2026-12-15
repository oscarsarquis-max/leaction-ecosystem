"""FICHA-01: gabarito, chaves e leitura da ficha. Não roda a suíte inteira."""

import json
from decimal import Decimal

from app.domain.gabarito import comparar
from app.domain.tracking import EVENTOS
from app.main import create_app
from fastapi.testclient import TestClient

from tests.conftest import criar_org, entrar
from tests.test_estoque import Api, farinha
from tests.test_receitas import _produto, _put


def test_tela_ficha_entra_nos_eventos_sem_tirar_os_de_hoje():
    assert "tela_ficha" in EVENTOS
    assert "tela_custos" in EVENTOS
    assert "tela_receitas" in EVENTOS


def test_comparar_ignora_so_a_tabela_nova_e_acusa_o_resto():
    antes = {"contagens": {"produtos": 1, "receitas": 2}, "organizacoes": {"demo": {"n": 1}}}
    depois = {
        "contagens": {"produtos": 1, "receitas": 2, "organizacao_funcoes": 0},
        "organizacoes": {"demo": {"n": 1.0}},
    }
    assert comparar(antes, depois) == []
    mudou = comparar(antes, {"contagens": {"produtos": 3, "receitas": 2}, "organizacoes": {"demo": {"n": 1}}})
    assert mudou == ["contagens.produtos"]


def test_gabarito_da_boulangerie_e_da_demo_repete(db):
    from sqlalchemy.orm import Session

    from app.db.session import get_loja_engine
    from app.domain.gabarito import montar

    from sqlalchemy import select

    from app.models.custos import ParametrosCusto
    from app.models.organizacao import Organizacao

    criar_org("boulangerie", fonte_loja=True)
    criar_org("demo", fonte_loja=False)
    for nome in ("boulangerie", "demo"):
        org = db.scalar(select(Organizacao).where(Organizacao.nome_curto == nome))
        db.add(ParametrosCusto(organizacao_id=org.id))
    db.flush()
    with Session(get_loja_engine()) as loja:
        primeiro = montar(db, loja)
        segundo = montar(db, loja)
    assert comparar(primeiro, segundo) == []
    assert set(primeiro["organizacoes"]) == {"boulangerie", "demo"}
    assert "organizacoes" in primeiro["contagens_cli"]
    db.rollback()


def _ligar(nome_curto: str, chave: str = "ficha_tecnica", ligada: bool = True) -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.db.escopo import ativar_escopo
    from app.db.session import get_engine
    from app.domain import funcoes
    from app.models.organizacao import Organizacao

    with Session(get_engine()) as sessao:
        org = sessao.scalar(select(Organizacao).where(Organizacao.nome_curto == nome_curto))
        ativar_escopo(sessao, org.id)
        funcoes.definir(sessao, org.id, chave, ligada)
        sessao.commit()


def _numeros(valor):
    if isinstance(valor, bool) or valor is None:
        return valor
    if isinstance(valor, (int, float)):
        return Decimal(str(valor))
    if isinstance(valor, dict):
        return {chave: _numeros(item) for chave, item in valor.items()}
    if isinstance(valor, list):
        return [_numeros(item) for item in valor]
    return valor


def test_ficha_desligada_responde_404_e_ligada_repete_custos_e_receita(client):
    api = Api(client, entrar(client, "padeiro", "dono"))
    assert api.get("/funcoes").json() == {"chaves": []}
    assert api.get("/fichas").status_code == 404

    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    agua_id = api.ingrediente("Água", "g", "Líquidos")
    sal_id = api.ingrediente("Sal", "g", "Sal e temperos")
    assert api.entrada([farinha()]).status_code == 201
    pao = _produto(api, "Pão francês")
    salvo = _put(
        api,
        pao["id"],
        linhas=[
            {"ingrediente_id": farinha_id, "quantidade": 500, "unidade": "g"},
            {"ingrediente_id": agua_id, "quantidade": 350, "unidade": "g"},
            {"ingrediente_id": sal_id, "quantidade": 10, "unidade": "g"},
        ],
        modo_fazer=["Misturar"],
    )
    assert salvo.status_code == 200, salvo.text
    publicada = api.post(f"/receitas/{pao['id']}/publicar", {"confirmar_sem_fermento": True})
    assert publicada.status_code == 200, publicada.text

    preparo = _produto(api, "Levain da casa", uso_venda=False, uso_componente=True, unidade_venda="un")
    assert _put(
        api,
        preparo["id"],
        linhas=[{"ingrediente_id": farinha_id, "quantidade": 100, "unidade": "g"}],
    ).status_code == 200
    assert api.post(f"/receitas/{preparo['id']}/publicar", {"confirmar_sem_fermento": True}).status_code == 200

    custos_antes = api.get("/custos").json()
    receitas_antes = api.get("/receitas").json()
    assert api.get(f"/fichas/{pao['id']}").status_code == 404
    assert api.get("/custos").json() == custos_antes
    assert api.get("/receitas").json() == receitas_antes

    _ligar("loja")
    assert api.get("/funcoes").json() == {"chaves": ["ficha_tecnica"]}
    lista = api.get("/fichas")
    assert lista.status_code == 200, lista.text
    ids = {item["id"] for item in lista.json()["fichas"]}
    assert pao["id"] in ids
    assert preparo["id"] in ids

    ficha = api.get(f"/fichas/{pao['id']}").json()
    receita = api.get(f"/receitas/{pao['id']}").json()
    produto_custo = next(item for item in api.get("/custos").json()["produtos"] if item["produto_id"] == pao["id"])
    assert [linha["quantidade"] for linha in ficha["linhas"]] == [linha["quantidade"] for linha in receita["linhas"]]
    assert [linha["percentual_padeiro"] for linha in ficha["linhas"]] == [
        linha["percentual_padeiro"] for linha in receita["linhas"]
    ]
    assert [linha["custo"] for linha in ficha["linhas"]] == [linha["custo"] for linha in receita["linhas"]]
    assert ficha["massa_total_g"] == receita["total_massa_g"]
    assert ficha["custo_ingredientes"] == receita["custo_total"]
    assert ficha["custo_parcial"] == receita["custo_parcial"]
    assert _numeros(ficha["hidratacao"]) == _numeros(receita["hidratacao"])
    assert _numeros(ficha["perdas"]) == _numeros(receita["perdas"])
    assert ficha["peso_final_g"] == receita["perdas"]["peso_final_g"]
    assert ficha["unidades"] == receita["perdas"]["unidades"]
    assert ficha["modo_fazer"] == receita["modo_fazer"] == ["Misturar"]
    assert ficha["tem_rascunho"] is False
    assert ficha["custos_unidade"]["custo_variavel"] == produto_custo["custo_variavel"]
    assert ficha["custos_unidade"]["rateio"] == produto_custo["rateio"]
    assert ficha["custos_unidade"]["custo_total"] == produto_custo["custo_total"]
    assert ficha["preco"]["regra"] == produto_custo["regra"]
    assert ficha["preco"]["origem"] == produto_custo["regra_origem"]
    assert ficha["preco"]["sugerido"] == produto_custo["preco_sugerido"]
    assert ficha["preco"]["loja"] == produto_custo["loja"]
    assert ficha["preco"]["preco_manual"] == produto_custo["preco_manual"]
    assert ficha["preco"]["balcao"] == produto_custo["preco_proprio"]
    farinha_linha = ficha["linhas"][0]
    assert farinha_linha["custo"] is not None
    assert farinha_linha["custo_por_kg_ou_l"] == farinha_linha["custo"] / (farinha_linha["quantidade"] / 1000)
    assert ficha["linhas"][1]["custo_por_kg_ou_l"] == 0
    assert ficha["ultima_entrada_custo"]

    preparo_ficha = api.get(f"/fichas/{preparo['id']}").json()
    preparo_receita = api.get(f"/receitas/{preparo['id']}").json()
    assert preparo_ficha["linhas"][0]["custo"] == preparo_receita["linhas"][0]["custo"]
    assert preparo_ficha["massa_total_g"] == preparo_receita["total_massa_g"]
    assert all(item["produto_id"] != preparo["id"] for item in api.get("/custos").json()["produtos"])
    assert api.get("/custos").json() == custos_antes
    assert api.get("/receitas").json() == receitas_antes


def test_organizacao_nao_ve_ficha_da_outra(client):
    a = Api(client, entrar(client, "dona-a", "dono", org="org-a"))
    farinha_id = a.ingrediente("Farinha de trigo", "g", "Farinhas")
    pao = _produto(a, "Pão da A")
    assert _put(
        a,
        pao["id"],
        linhas=[{"ingrediente_id": farinha_id, "quantidade": 200, "unidade": "g"}],
    ).status_code == 200
    assert a.post(f"/receitas/{pao['id']}/publicar", {"confirmar_sem_fermento": True}).status_code == 200
    _ligar("org-a")
    with TestClient(create_app(), base_url="http://testserver") as client_b:
        b = Api(client_b, entrar(client_b, "dono-b", "dono", org="org-b", fonte_loja=False))
        _ligar("org-b")
        assert b.get("/fichas").status_code == 200
        assert b.get("/fichas").json() == {"fichas": []}
        assert b.get(f"/fichas/{pao['id']}").status_code == 404
        assert a.get(f"/fichas/{pao['id']}").status_code == 200


def test_cli_comparar_sai_1_quando_difere(tmp_path):
    from app.cli import main

    antes = tmp_path / "antes.json"
    depois = tmp_path / "depois.json"
    antes.write_text(json.dumps({"contagens": {"produtos": 1}}), encoding="utf-8")
    depois.write_text(json.dumps({"contagens": {"produtos": 1}}), encoding="utf-8")
    assert main(["gabarito", "--comparar", str(antes), str(depois)]) == 0
    depois.write_text(json.dumps({"contagens": {"produtos": 2}}), encoding="utf-8")
    assert main(["gabarito", "--comparar", str(antes), str(depois)]) == 1
