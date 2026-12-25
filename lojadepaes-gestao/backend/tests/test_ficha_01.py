"""FICHA-01: gabarito, chaves e leitura da ficha. Não roda a suíte inteira."""

import json
from decimal import ROUND_HALF_UP, Decimal

from app.domain.gabarito import comparar
from app.domain.tracking import EVENTOS
from app.main import create_app
from fastapi.testclient import TestClient

from tests.conftest import criar_org, entrar
from tests.test_estoque import Api, farinha
from tests.test_receitas import _produto, _put


def test_tela_ficha_entra_nos_eventos_sem_tirar_os_de_hoje():
    assert "tela_ficha" in EVENTOS
    assert "ficha_imprimir" in EVENTOS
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


def _dec(valor):
    if valor is None:
        return None
    return Decimal(str(valor))


def _igual(esquerda, direita):
    assert _dec(esquerda) == _dec(direita)


def _centavos(valor):
    if valor is None:
        return None
    return Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def test_ficha_desligada_responde_404_e_ligada_repete_custos_e_receita(client):
    api = Api(client, entrar(client, "padeiro", "dono"))
    # RECIPO-12: sem linha a ficha vale para todos; o cliente que desliga a chave volta ao Recipo de antes
    _ligar("loja", ligada=False)
    assert api.get("/funcoes").json() == {"chaves": ["menu_novo"], "funcoes": ["menu_novo"]}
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
    assert api.get("/funcoes").json() == {"chaves": ["ficha_tecnica", "menu_novo"], "funcoes": ["ficha_tecnica", "menu_novo"]}
    lista = api.get("/fichas")
    assert lista.status_code == 200, lista.text
    ids = {item["produto_id"] for item in lista.json()["fichas"]}
    assert pao["id"] in ids
    assert preparo["id"] in ids

    ficha = api.get(f"/fichas/{pao['id']}").json()
    receita = api.get(f"/receitas/{pao['id']}").json()
    produto_custo = next(item for item in api.get("/custos").json()["produtos"] if item["produto_id"] == pao["id"])
    assert "custo_variavel_exato" not in produto_custo
    assert "custo_total_exato" not in produto_custo
    for linha_ficha, linha_receita in zip(ficha["linhas"], receita["linhas"], strict=True):
        _igual(linha_ficha["peso_bruto"], linha_receita["quantidade"])
        _igual(linha_ficha["peso_liquido"], linha_receita["quantidade"])
        assert linha_ficha["fator_correcao"] == "1"
        _igual(linha_ficha["percentual_padeiro"], linha_receita["percentual_padeiro"])
        _igual(linha_ficha["custo"], linha_receita["custo"])
        assert linha_ficha["sem_custo"] is (linha_receita["custo"] is None)
    _igual(ficha["rendimento"]["massa_total_g"], receita["total_massa_g"])
    _igual(ficha["totais"]["peso_bruto"], receita["total_massa_g"])
    _igual(ficha["totais"]["custo_ingredientes"], receita["custo_total"])
    assert ficha["totais"]["custo_parcial"] is receita["custo_parcial"]
    hid = receita["hidratacao"] or {}
    _igual(ficha["hidratacao"]["total"], hid.get("percentual"))
    _igual(ficha["hidratacao"]["so_agua"], hid.get("percentual_so_agua"))
    perdas = receita["perdas"]
    _igual(ficha["rendimento"]["perda_processo_pct"], perdas["processo"]["percentual"])
    _igual(ficha["rendimento"]["perda_coccao_pct"], perdas["coccao"]["percentual"])
    assert ficha["rendimento"]["pecas"] == perdas["unidades"]
    _igual(ficha["rendimento"]["massa_peca_g"], perdas["peso_cru_g"])
    _igual(ficha["rendimento"]["peso_final_peca_g"], perdas["peso_final_g"])
    if perdas["processo"]["percentual"] is None or not perdas["unidades"]:
        assert ficha["rendimento"]["perda_processo_g"] is None
        assert ficha["rendimento"]["massa_dividir_g"] is None
        assert ficha["rendimento"]["sobra_g"] is None
    else:
        massa = Decimal(str(receita["total_massa_g"]))
        perda = massa * Decimal(str(perdas["processo"]["percentual"])) / Decimal(100)
        dividir = massa - perda
        _igual(ficha["rendimento"]["perda_processo_g"], perda)
        _igual(ficha["rendimento"]["massa_dividir_g"], dividir)
        if perdas["peso_cru_g"] is not None:
            cru = Decimal(str(perdas["peso_cru_g"]))
            pecas = Decimal(int(perdas["unidades"]))
            sobra = dividir - pecas * cru
            _igual(ficha["rendimento"]["sobra_g"], sobra)
            _igual(perda + sobra + pecas * cru, massa)
    assert ficha["modo_de_preparo"] == receita["modo_fazer"] == ["Misturar"]
    assert ficha["versao"]["tem_rascunho"] is False
    assert ficha["escala"] is None
    assert ficha["precos"]["revenda"] is None
    assert ficha["custos_unidade"]["embalagem"] == "0"
    assert ficha["custos_unidade"]["outros"] == "0"
    assert _centavos(ficha["custos_unidade"]["ingredientes"]) == _dec(produto_custo["custo_variavel"])
    assert _centavos(ficha["custos_unidade"]["fixo_rateado"]) == _dec(produto_custo["rateio"])
    assert _centavos(ficha["custos_unidade"]["total"]) == _dec(produto_custo["custo_total"])
    balcao = ficha["precos"]["balcao"]
    if produto_custo["regra"] is None:
        assert balcao["regra"] is None
    else:
        assert balcao["regra"]["tipo"] == produto_custo["regra"]["tipo"]
        _igual(balcao["regra"]["valor"], produto_custo["regra"]["valor"])
    assert balcao["origem"] == produto_custo["regra_origem"]
    _igual(balcao["sugerido"], produto_custo["preco_sugerido"])
    if produto_custo["loja"]:
        um = next((p for p in produto_custo["loja"] if p.get("unidades") == 1), produto_custo["loja"][0])
        praticado = um["preco_por_unidade"]
    elif produto_custo["preco_manual"] is not None:
        praticado = produto_custo["preco_manual"]
    else:
        praticado = None
    _igual(balcao["praticado"], praticado)
    if praticado is None:
        assert balcao["resultado"] is None
        assert balcao["margem_real"] is None
    else:
        resultado = Decimal(str(praticado)) - Decimal(ficha["custos_unidade"]["total"])
        _igual(balcao["resultado"], resultado)
        _igual(balcao["margem_real"], resultado / Decimal(str(praticado)) * Decimal(100))
    farinha_linha = ficha["linhas"][0]
    assert farinha_linha["custo"] is not None
    bruto = Decimal(farinha_linha["custo"]) / (Decimal(farinha_linha["peso_bruto"]) / Decimal(1000))
    assert Decimal(farinha_linha["custo_kg"]) == _centavos(bruto)
    assert Decimal(ficha["linhas"][1]["custo_kg"]) == 0
    assert ficha["ultimo_custo_em"]
    item = next(entrada for entrada in lista.json()["fichas"] if entrada["produto_id"] == pao["id"])
    assert item["tipo"] == "venda"
    assert item["unidade_custo"] == "peca"
    _igual(item["custo_unidade"], produto_custo["custo_total"])

    preparo_ficha = api.get(f"/fichas/{preparo['id']}").json()
    preparo_receita = api.get(f"/receitas/{preparo['id']}").json()
    assert preparo_ficha["produto"]["tipo"] == "preparo"
    assert preparo_ficha["precos"]["balcao"] is None
    assert preparo_ficha["rendimento"]["pecas"] is None
    assert preparo_ficha["rendimento"]["gramas"]
    _igual(preparo_ficha["linhas"][0]["custo"], preparo_receita["linhas"][0]["custo"])
    _igual(preparo_ficha["rendimento"]["massa_total_g"], preparo_receita["total_massa_g"])
    item_preparo = next(entrada for entrada in lista.json()["fichas"] if entrada["produto_id"] == preparo["id"])
    assert item_preparo["unidade_custo"] == "kg"
    assert item_preparo["preco_balcao"] is None
    assert item_preparo["rendimento"]["pecas"] is None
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
