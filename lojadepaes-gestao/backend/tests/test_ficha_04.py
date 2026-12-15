"""FICHA-04: conversão, fator, embalagem, revenda, kit, clientes e fornecedores.

Com os campos novos vazios, custo, % do padeiro e massa continuam os da receita líquida.
"""

from decimal import Decimal

import pytest
from app.main import create_app
from fastapi.testclient import TestClient

from tests.conftest import entrar
from tests.test_estoque import Api, farinha, validade_em
from tests.test_receitas import _produto, _put


@pytest.fixture()
def api(client):
    return Api(client, entrar(client, "padeiro", "dono"))


def _publicar(api, produto_id):
    return api.c.post(
        f"/api/v1/receitas/{produto_id}/publicar",
        headers=api.h,
        json={"confirmar_sem_fermento": True},
    )


def _custo(api, produto_id):
    linha = next(p for p in api.get("/custos").json()["produtos"] if p["produto_id"] == produto_id)
    return linha


def _ligar_ficha():
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.db.escopo import ativar_escopo
    from app.db.session import get_engine
    from app.domain.funcoes import definir
    from app.models.organizacao import Organizacao

    with Session(get_engine()) as sessao:
        org = sessao.scalar(select(Organizacao).where(Organizacao.nome_curto == "loja"))
        ativar_escopo(sessao, org.id)
        definir(sessao, org.id, "ficha_tecnica", True)
        sessao.commit()


def test_campos_vazios_nao_mudam_custo_nem_percentual(api):
    agua = api.ingrediente("Água", "g", "Outros")
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    assert api.entrada([farinha(custo=4.5)]).status_code == 201
    pao = _produto(api, "Pão neutro")
    salvo = _put(
        api,
        pao["id"],
        linhas=[
            {"ingrediente_id": farinha_id, "quantidade": 1000, "unidade": "g"},
            {"ingrediente_id": agua, "quantidade": 600, "unidade": "g"},
        ],
        rendimento_quantidade=10,
        rendimento_unidade="un",
    )
    assert salvo.status_code == 200, salvo.text
    corpo = salvo.json()
    linhas = {linha["nome"]: linha for linha in corpo["linhas"]}
    assert linhas["Farinha de trigo"]["percentual_padeiro"] == pytest.approx(100)
    assert linhas["Água"]["percentual_padeiro"] == pytest.approx(60)
    assert corpo["total_massa_g"] == pytest.approx(1600)
    # 1 kg a R$ 4,50; a água não tem custo. Sem fator, o custo é o líquido.
    assert linhas["Farinha de trigo"]["custo"] == pytest.approx(4.5)
    assert linhas["Farinha de trigo"]["fator_correcao"] == pytest.approx(1)


def test_litro_de_leite_vira_1030_gramas_e_sem_densidade_recusa(api):
    leite = api.ingrediente("Leite", "g", "Laticínios")
    pao = _produto(api, "Pão de leite")
    sem = _put(
        api,
        pao["id"],
        linhas=[{"ingrediente_id": leite, "quantidade": 1, "unidade": "l"}],
    )
    assert sem.status_code == 422
    assert sem.json()["detail"]["codigo"] == "falta_conversao"
    assert "densidade" in sem.json()["detail"]["mensagem"]
    patch = api.c.patch(
        f"/api/v1/ingredientes/{leite}",
        json={"densidade_g_ml": "1.03"},
        headers=api.h,
    )
    assert patch.status_code == 200, patch.text
    com = _put(
        api,
        pao["id"],
        linhas=[{"ingrediente_id": leite, "quantidade": 1, "unidade": "l"}],
    )
    assert com.status_code == 200, com.text
    assert com.json()["total_massa_g"] == pytest.approx(1030)


def test_fator_aumenta_o_bruto_e_o_custo_e_deixa_o_percentual(api):
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    assert api.entrada([farinha(custo=4)]).status_code == 201
    pao = _produto(api, "Pão com perda")
    salvo = _put(
        api,
        pao["id"],
        linhas=[
            {
                "ingrediente_id": farinha_id,
                "quantidade": 2000,
                "unidade": "g",
                "fator_correcao": "1.25",
            }
        ],
    )
    assert salvo.status_code == 200, salvo.text
    linha = salvo.json()["linhas"][0]
    assert linha["percentual_padeiro"] == pytest.approx(100)
    assert linha["quantidade"] == pytest.approx(2000)
    # 2 kg líquidos × 1,25 = 2,5 kg a R$ 4/kg.
    assert linha["custo"] == pytest.approx(10)


def test_ficha_mostra_bruto_e_embalagem(api):
    _ligar_ficha()
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    assert api.entrada([farinha(custo=4)]).status_code == 201
    pao = _produto(api, "Pão embalado")
    assert _put(
        api,
        pao["id"],
        linhas=[{"ingrediente_id": farinha_id, "quantidade": 2000, "unidade": "g", "fator_correcao": "1.25"}],
        rendimento_quantidade=10,
        rendimento_unidade="un",
    ).status_code == 200
    publicado = _publicar(api, pao["id"])
    assert publicado.status_code == 200, publicado.text
    api.c.put(
        f"/api/v1/custos/produtos/{pao['id']}/regra",
        json={"regra": {"tipo": "markup", "valor": 3}},
        headers=api.h,
    )
    antes = _custo(api, pao["id"])
    extras = api.c.put(
        f"/api/v1/custos/produtos/{pao['id']}/extras",
        json={"custo_embalagem": "0.35", "custo_outros": None},
        headers=api.h,
    )
    assert extras.status_code == 200, extras.text
    depois = _custo(api, pao["id"])
    assert Decimal(str(depois["custo_variavel"])) == Decimal(str(antes["custo_variavel"])) + Decimal("0.35")
    assert Decimal(str(depois["preco_sugerido"])) == Decimal(str(antes["preco_sugerido"])) + Decimal("1.05")
    ficha = api.get(f"/fichas/{pao['id']}").json()
    linha = ficha["linhas"][0]
    assert Decimal(linha["fator_correcao"]) == Decimal("1.25")
    assert Decimal(linha["peso_bruto"]) == Decimal("2500")
    assert Decimal(linha["peso_liquido"]) == Decimal("2000")
    assert ficha["custos_unidade"]["embalagem"] == "0.35"


def test_revenda_produto_vence_familia_e_geral(api):
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    assert api.entrada([farinha(custo=4)]).status_code == 201
    familia = api.c.post("/api/v1/familias", json={"nome": "Pães"}, headers=api.h).json()
    pao = _produto(api, "Pão revenda", familia_id=familia["id"])
    assert _put(
        api,
        pao["id"],
        linhas=[{"ingrediente_id": farinha_id, "quantidade": 1000, "unidade": "g"}],
        rendimento_quantidade=10,
        rendimento_unidade="un",
    ).status_code == 200
    assert _publicar(api, pao["id"]).status_code == 200
    api.c.put("/api/v1/custos/parametros", json={"regra_revenda": {"tipo": "markup", "valor": 2}}, headers=api.h)
    api.c.put(
        f"/api/v1/custos/familias/{familia['id']}/regra-revenda",
        json={"regra": {"tipo": "markup", "valor": 3}},
        headers=api.h,
    )
    linha = _custo(api, pao["id"])
    assert linha["regra_revenda_origem"] == "familia"
    api.c.put(
        f"/api/v1/custos/produtos/{pao['id']}/regra-revenda",
        json={"regra": {"tipo": "margem", "valor": 50}},
        headers=api.h,
    )
    linha = _custo(api, pao["id"])
    assert linha["regra_revenda_origem"] == "produto"
    assert linha["regra_revenda"]["tipo"] == "margem"


def test_kit_soma_os_itens_conta_no_limite_e_recusa_kit(api, db):
    from sqlalchemy import select

    from app.models.organizacao import Organizacao

    org = db.scalar(select(Organizacao).where(Organizacao.nome_curto == "loja"))
    org.plano = "gratuito"
    db.commit()
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    assert api.entrada([farinha(custo=4, quantidade=10, unidade="kg")]).status_code == 201
    pao = _produto(api, "Pão do kit")
    assert _put(
        api,
        pao["id"],
        linhas=[{"ingrediente_id": farinha_id, "quantidade": 1000, "unidade": "g"}],
        rendimento_quantidade=10,
        rendimento_unidade="un",
    ).status_code == 200
    assert _publicar(api, pao["id"]).status_code == 200
    baguete = _produto(api, "Baguete do kit")
    assert _put(
        api,
        baguete["id"],
        linhas=[{"ingrediente_id": farinha_id, "quantidade": 500, "unidade": "g"}],
        rendimento_quantidade=10,
        rendimento_unidade="un",
    ).status_code == 200
    assert _publicar(api, baguete["id"]).status_code == 200
    geleia_id = api.ingrediente("Geleia", "un", "Outros")
    entrada_resp = api.entrada(
        [
            {
                "item_nome": "Geleia",
                "marca": "Casa",
                "unidade_controle": "embalagem",
                "conteudo_embalagem": 1,
                "ingrediente_id": geleia_id,
                "quantidade": 6,
                "unidade": "emb",
                "custo": 9,
                "validade": validade_em(90),
            }
        ]
    )
    assert entrada_resp.status_code == 201, entrada_resp.text
    item_id = entrada_resp.json()["linhas"][0]["item_id"]
    comprado = api.c.post(
        "/api/v1/produtos",
        json={"nome": "Geleia", "modalidade": "comprado", "unidade_venda": "un", "item_estoque_id": item_id, "confirmado_inexistente": True},
        headers=api.h,
    )
    assert comprado.status_code == 201, comprado.text
    kit = api.c.post(
        "/api/v1/kits",
        json={
            "nome": "Cesta",
            "itens": [
                {"item_id": pao["id"], "quantidade": "1"},
                {"item_id": baguete["id"], "quantidade": "2"},
                {"item_id": comprado.json()["id"], "quantidade": "1"},
            ],
        },
        headers=api.h,
    )
    assert kit.status_code == 201, kit.text
    corpo = kit.json()
    assert [c["nome"] for c in corpo["composicao"]] == ["Pão do kit", "Baguete do kit", "Geleia"]
    soma = sum(Decimal(c["custo"]) for c in corpo["composicao"])
    assert Decimal(corpo["custos_unidade"]["ingredientes"]) == soma
    for peca in corpo["composicao"]:
        assert Decimal(peca["quantidade"]) * Decimal(peca["custo_unidade"]) == Decimal(peca["custo"])
    dentro = api.c.post(
        "/api/v1/kits",
        json={"nome": "Cesta da cesta", "itens": [{"item_id": kit.json()["id"], "quantidade": "1"}]},
        headers=api.h,
    )
    assert dentro.status_code == 422
    assert dentro.json()["detail"]["codigo"] == "kit_dentro_de_kit"
    # gratuito permite 5 receitas: 2 pães + 1 kit = 3. Mais dois kits cabem; o seguinte não.
    for nome in ("Kit 2", "Kit 3"):
        assert api.c.post(
            "/api/v1/kits",
            json={"nome": nome, "itens": [{"item_id": pao["id"], "quantidade": "1"}]},
            headers=api.h,
        ).status_code == 201
    estouro = api.c.post(
        "/api/v1/kits",
        json={"nome": "Kit 4", "itens": [{"item_id": pao["id"], "quantidade": "1"}]},
        headers=api.h,
    )
    assert estouro.status_code == 409
    assert estouro.json()["detail"]["codigo"] == "limite_plano"


def test_isolamento_de_clientes_fornecedores_itens_e_kits(client):
    a = Api(client, entrar(client, "dona-a", "dono", org="org-a"))
    with TestClient(create_app(), base_url="http://testserver") as client_b:
        b = Api(client_b, entrar(client_b, "dono-b", "dono", org="org-b", fonte_loja=False))
        cliente = a.c.post("/api/v1/clientes", json={"nome": "Padaria do lado", "tipo": "revenda"}, headers=a.h)
        assert cliente.status_code == 201, cliente.text
        assert b.c.get(f"/api/v1/clientes/{cliente.json()['id']}", headers=b.h).status_code == 404
        fornecedor = a.c.post("/api/v1/fornecedores", json={"nome": "Moinho", "documento": "12345678901"}, headers=a.h)
        assert fornecedor.status_code == 201, fornecedor.text
        assert b.c.get(f"/api/v1/fornecedores/{fornecedor.json()['id']}", headers=b.h).status_code == 404
        farinha_id = a.ingrediente("Farinha de trigo", "g", "Farinhas")
        assert farinha_id not in {i["id"] for i in b.get("/itens").json()["itens"]}
        pao = _produto(a, "Pão isolado")
        assert _put(a, pao["id"], linhas=[{"ingrediente_id": farinha_id, "quantidade": 100, "unidade": "g"}]).status_code == 200
        kit = a.c.post("/api/v1/kits", json={"nome": "Kit isolado", "itens": [{"item_id": pao["id"], "quantidade": "1"}]}, headers=a.h)
        assert kit.status_code == 201, kit.text
        assert b.c.get(f"/api/v1/kits/{kit.json()['id']}", headers=b.h).status_code == 404
