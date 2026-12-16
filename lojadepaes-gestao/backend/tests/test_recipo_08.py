"""RECIPO-08: resumo do período, custo pela comanda e vendas do dia. Não move estoque."""

import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from app.db.session import get_engine
from app.domain.estoque import carregar_visao
from app.domain.receitas import custo_por_base
from app.main import create_app
from app.models.estoque import Ingrediente
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import entrar
from tests.test_estoque import Api, farinha
from tests.test_receitas import _produto
from tests.test_recipo_07 import _hoje, _manha, _publicar, _sem_peso, _sessao

EXEMPLO = Path(__file__).resolve().parents[2] / "frontend" / "src" / "relatorios" / "resumo-exemplo.json"
CHAVES = {
    "de", "ate", "hoje", "dia_aberto", "organizacao", "gerado_em", "destaques",
    "producao", "consumo", "vendas", "compras", "estoque", "avisos",
}
DESTAQUES = {
    "planejado", "produzido", "ordens_concluidas", "ordens_pendentes", "custo_producao",
    "custo_parcial", "vendido", "compras", "abaixo_minimo", "vencendo",
}


def _api(client, usuario="padeiro-08", papel="dono", **opcoes):
    opcoes.setdefault("fonte_loja", False)
    return Api(client, entrar(client, usuario, papel, **opcoes))


def _enviar(api, rota, corpo):
    return api.c.put(f"/api/v1{rota}", json=corpo, headers=api.h)


def _tarde(api):
    return next(item for item in api.get("/producao/fornadas").json()["fornadas"] if item["nome"] == "Tarde 13:00")


def _ordem(api, produto_id, unidades, dia, fornada_id):
    resposta = api.post(
        "/producao/ordens",
        {"data": dia.isoformat(), "fornada_id": fornada_id, "produto_id": produto_id, "unidades": unidades},
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def _concluir(api, ordem_id, unidades):
    resposta = api.post(
        "/producao/ordens/concluir",
        {"ordens": [{"id": ordem_id, "unidades_produzidas": unidades}]},
    )
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _sem_float(valor, caminho=""):
    if isinstance(valor, float):
        raise AssertionError(caminho)
    if isinstance(valor, dict):
        for chave, item in valor.items():
            _sem_float(item, f"{caminho}.{chave}")
    elif isinstance(valor, list):
        for indice, item in enumerate(valor):
            _sem_float(item, f"{caminho}[{indice}]")


def _contrato(corpo):
    assert set(corpo) == CHAVES
    assert set(corpo["destaques"]) == DESTAQUES
    assert set(corpo["producao"]) == {"itens", "pendentes"}
    assert set(corpo["consumo"]) == {"itens", "total_custo", "custo_parcial", "avisos"}
    assert set(corpo["compras"]) == {"itens", "total", "sem_valor"}
    assert set(corpo["estoque"]) == {"abaixo_minimo", "vencendo"}
    if corpo["vendas"] is not None:
        assert set(corpo["vendas"]) == {"dias_lancados", "dias_no_periodo", "itens", "total"}
        for item in corpo["vendas"]["itens"]:
            assert set(item) == {"produto_id", "produto", "produzido", "vendido", "preco", "valor", "sobra"}
    for item in corpo["producao"]["itens"]:
        assert set(item) == {
            "produto_id", "produto", "planejado", "produzido", "diferenca", "custo", "custo_unidade", "custo_parcial",
        }
    for item in corpo["consumo"]["itens"]:
        assert set(item) == {"ingrediente_id", "nome", "unidade_base", "quantidade", "custo"}
    _sem_float(corpo)


def test_contrato_do_exemplo_e_do_resumo(client):
    exemplo = json.loads(EXEMPLO.read_text(encoding="utf-8"))
    _contrato(exemplo)
    api = _api(client, "contrato-08")
    ontem = (_hoje(api) - timedelta(days=1)).isoformat()
    corpo = api.get("/relatorios/resumo").json()
    _contrato(corpo)
    assert corpo["de"] == ontem and corpo["ate"] == ontem
    assert corpo["dia_aberto"] is False
    assert corpo["vendas"]["itens"] == [] and corpo["vendas"]["total"] is None
    assert corpo["vendas"]["dias_no_periodo"] == 1


def test_custo_bate_com_o_consumo_e_a_perda_fica_na_unidade(client):
    api = _api(client, "custo-08")
    ontem = _hoje(api) - timedelta(days=1)
    resposta = api.entrada(
        [farinha(quantidade=1, unidade="kg", custo=None, valor_pago="10.00")],
        data=ontem.isoformat(),
        fornecedor="texto antigo",
    )
    assert resposta.status_code == 201, resposta.text
    farinha_id = api.ingrediente("Farinha de trigo")
    sal_id = api.ingrediente("Sal")
    pao = _produto(api, "Pão da conta")
    outro = _produto(api, "Focaccia")
    _publicar(
        api,
        pao["id"],
        [
            {"ingrediente_id": farinha_id, "quantidade": 100, "unidade": "g"},
            {"ingrediente_id": sal_id, "quantidade": 10, "unidade": "g"},
        ],
    )
    _sem_peso(pao["id"])
    manha = _manha(api)["id"]
    feita = _ordem(api, pao["id"], 40, ontem, manha)
    _concluir(api, feita["id"], 38)
    _ordem(api, pao["id"], 10, ontem, _tarde(api)["id"])
    _ordem(api, outro["id"], 12, ontem, manha)

    corpo = api.get("/relatorios/resumo", de=ontem.isoformat(), ate=ontem.isoformat()).json()
    _contrato(corpo)
    item = next(linha for linha in corpo["producao"]["itens"] if linha["produto_id"] == pao["id"])
    focaccia = next(linha for linha in corpo["producao"]["itens"] if linha["produto_id"] == outro["id"])
    assert item["planejado"] == 50 and item["produzido"] == 38 and item["diferenca"] == -2
    assert focaccia["produzido"] is None and focaccia["custo"] is None and focaccia["custo_parcial"] is False
    assert len(corpo["producao"]["pendentes"]) == 2
    farinha_linha = next(linha for linha in corpo["consumo"]["itens"] if linha["ingrediente_id"] == farinha_id)
    sal_linha = next(linha for linha in corpo["consumo"]["itens"] if linha["ingrediente_id"] == sal_id)
    assert Decimal(farinha_linha["quantidade"]) == Decimal(4000)
    assert Decimal(sal_linha["quantidade"]) == Decimal(400)
    assert sal_linha["custo"] is None and item["custo_parcial"] is True
    assert item["custo"] == farinha_linha["custo"] == corpo["consumo"]["total_custo"] == corpo["destaques"]["custo_producao"]
    assert Decimal(item["custo_unidade"]) == Decimal(item["custo"]) / Decimal(38)
    assert item["custo_unidade"] == format(Decimal(item["custo"]) / Decimal(38), "f")
    with _sessao(pao["id"]) as db:
        visao = carregar_visao(db)
        unitario = custo_por_base(db, visao, db.get(Ingrediente, UUID(farinha_id)))
    assert Decimal(item["custo"]) == Decimal(4000) * unitario
    assert corpo["destaques"]["ordens_concluidas"] == 1 and corpo["destaques"]["ordens_pendentes"] == 2
    assert corpo["destaques"]["planejado"] == 62 and corpo["destaques"]["produzido"] == 38


def test_decimal_sem_perda_na_ficha_e_no_preco(client):
    api = _api(client, "decimal-08")
    ontem = _hoje(api) - timedelta(days=1)
    assert api.entrada(
        [farinha(item_nome="Farinha miúda", ingrediente_nome="Farinha miúda", quantidade=1, unidade="kg", custo=None, valor_pago="10")],
        data=ontem.isoformat(),
    ).status_code == 201
    ingrediente = api.ingrediente("Farinha miúda")
    miudo = _produto(api, "Pão miúdo")
    _publicar(api, miudo["id"], [{"ingrediente_id": ingrediente, "quantidade": 100, "unidade": "g"}])
    with get_engine().begin() as conn:
        conn.execute(
            text(
                """
                UPDATE receita_versoes SET linhas = (
                    SELECT json_agg(
                        CASE WHEN item->>'ingrediente_id' = :ing
                        THEN jsonb_set(item::jsonb, '{quantidade}', '0.333333')::json
                        ELSE item END
                        ORDER BY ordinalidade
                    )
                    FROM json_array_elements(linhas) WITH ORDINALITY AS t(item, ordinalidade)
                )
                WHERE receita_id IN (SELECT id FROM receitas WHERE produto_id = :id)
                """
            ),
            {"id": miudo["id"], "ing": ingrediente},
        )
    _sem_peso(miudo["id"])
    ordem = _ordem(api, miudo["id"], 3, ontem, _manha(api)["id"])
    _concluir(api, ordem["id"], 3)
    salvo = _enviar(
        api,
        "/relatorios/vendas-dia",
        {"data": ontem.isoformat(), "linhas": [{"produto_id": miudo["id"], "vendido": "380", "preco": "0.95"}]},
    )
    assert salvo.status_code == 200, salvo.text
    corpo = api.get("/relatorios/resumo", de=ontem.isoformat(), ate=ontem.isoformat()).json()
    linha = corpo["consumo"]["itens"][0]
    assert linha["quantidade"] == "0.999999"
    with _sessao(miudo["id"]) as db:
        visao = carregar_visao(db)
        unitario = custo_por_base(db, visao, db.get(Ingrediente, UUID(ingrediente)))
    assert Decimal(linha["custo"]) == Decimal("0.999999") * unitario
    assert linha["custo"] == corpo["consumo"]["total_custo"]
    venda = corpo["vendas"]["itens"][0]
    assert Decimal(venda["valor"]) == Decimal("0.95") * Decimal("380")
    assert "999" not in venda["valor"]
    assert venda["produzido"] == 3
    assert Decimal(venda["sobra"]) == Decimal(3) - Decimal(venda["vendido"])


def test_vendas_preco_medio_sobra_e_dias(client):
    api = _api(client, "vendas-08")
    hoje = _hoje(api)
    ontem = hoje - timedelta(days=1)
    ante = hoje - timedelta(days=2)
    pao = _produto(api, "Pão vendido")
    ordem = _ordem(api, pao["id"], 40, ontem, _manha(api)["id"])
    _concluir(api, ordem["id"], 38)
    primeiro = _enviar(
        api,
        "/relatorios/vendas-dia",
        {"data": ante.isoformat(), "linhas": [{"produto_id": pao["id"], "vendido": "10", "preco": "4.00"}]},
    )
    segundo = _enviar(
        api,
        "/relatorios/vendas-dia",
        {"data": ontem.isoformat(), "linhas": [{"produto_id": pao["id"], "vendido": "30", "preco": "2.50"}]},
    )
    assert primeiro.status_code == 200 and segundo.status_code == 200
    corpo = api.get("/relatorios/resumo", de=ante.isoformat(), ate=ontem.isoformat()).json()
    venda = corpo["vendas"]["itens"][0]
    assert corpo["vendas"]["dias_lancados"] == 2 and corpo["vendas"]["dias_no_periodo"] == 2
    assert Decimal(venda["vendido"]) == Decimal("40")
    assert Decimal(venda["valor"]) == Decimal("10") * Decimal("4.00") + Decimal("30") * Decimal("2.50")
    assert Decimal(venda["preco"]) == Decimal(venda["valor"]) / Decimal(venda["vendido"])
    assert venda["produzido"] == 38
    assert Decimal(venda["sobra"]) == Decimal(38) - Decimal(venda["vendido"])
    assert corpo["dia_aberto"] is False


def test_compras_com_e_sem_valor(client):
    api = _api(client, "compras-08")
    ontem = _hoje(api) - timedelta(days=1)
    fornecedor = api.post("/fornecedores", {"nome": "Moinho do Vale"})
    assert fornecedor.status_code == 201, fornecedor.text
    com_valor = api.entrada(
        [farinha(quantidade=1, unidade="kg", custo=None, valor_pago="12.50")],
        data=ontem.isoformat(),
        fornecedor="texto antigo",
        fornecedor_id=fornecedor.json()["id"],
    )
    sem_valor = api.entrada(
        [farinha(item_nome="Açúcar a granel", ingrediente_nome="Açúcar", quantidade=1, unidade="kg", custo=None)],
        data=ontem.isoformat(),
        fornecedor="Balcão",
    )
    assert com_valor.status_code == 201, com_valor.text
    assert sem_valor.status_code == 201, sem_valor.text
    compras = api.get("/relatorios/resumo", de=ontem.isoformat(), ate=ontem.isoformat()).json()["compras"]
    por_nome = {item["fornecedor"]: item for item in compras["itens"]}
    assert Decimal(por_nome["Moinho do Vale"]["valor"]) == Decimal("12.50")
    assert por_nome["Moinho do Vale"]["linhas"] == 1
    assert por_nome["Balcão"]["valor"] is None
    assert compras["sem_valor"] == 1
    assert Decimal(compras["total"]) == Decimal("12.50")


def test_periodo_invalido(client):
    api = _api(client, "periodo-08")
    hoje = _hoje(api)
    invertido = api.get("/relatorios/resumo", de=hoje.isoformat(), ate=(hoje - timedelta(days=1)).isoformat())
    futuro = api.get("/relatorios/resumo", de=(hoje + timedelta(days=1)).isoformat(), ate=(hoje + timedelta(days=1)).isoformat())
    longo = api.get("/relatorios/resumo", de=(hoje - timedelta(days=93)).isoformat(), ate=hoje.isoformat())
    assert invertido.status_code == 422 and "depois da final" in invertido.json()["detail"]["mensagem"]
    assert futuro.status_code == 422 and "futuro" in futuro.json()["detail"]["mensagem"]
    assert longo.status_code == 422 and "92" in longo.json()["detail"]["mensagem"]
    limite = api.get("/relatorios/resumo", de=(hoje - timedelta(days=91)).isoformat(), ate=hoje.isoformat())
    assert limite.status_code == 200, limite.text
    assert limite.json()["dia_aberto"] is True and limite.json()["vendas"]["dias_no_periodo"] == 92


def test_escopo_por_organizacao(client):
    a = _api(client, "escopo-a-08")
    ontem = _hoje(a) - timedelta(days=1)
    pao = _produto(a, "Pão da casa A")
    ordem = _ordem(a, pao["id"], 4, ontem, _manha(a)["id"])
    _concluir(a, ordem["id"], 4)
    assert _enviar(
        a, "/relatorios/vendas-dia", {"data": ontem.isoformat(), "linhas": [{"produto_id": pao["id"], "vendido": "1", "preco": "2"}]}
    ).status_code == 200
    with TestClient(create_app(), base_url="http://testserver") as outro:
        b = _api(outro, "escopo-b-08", org="org-b-08")
        vista = b.get("/relatorios/resumo", de=ontem.isoformat(), ate=ontem.isoformat()).json()
    casa = a.get("/relatorios/resumo", de=ontem.isoformat(), ate=ontem.isoformat()).json()
    assert vista["producao"]["itens"] == [] and vista["vendas"]["itens"] == []
    assert any(item["produto_id"] == pao["id"] for item in casa["vendas"]["itens"])


def test_put_substitui_valida_limpa_e_recusa_a_loja(client):
    api = _api(client, "put-08")
    ontem = (_hoje(api) - timedelta(days=1)).isoformat()
    pao = _produto(api, "Pão do lançamento")
    bolo = _produto(api, "Sonho de creme")
    ordem = _ordem(api, pao["id"], 4, date.fromisoformat(ontem), _manha(api)["id"])
    _concluir(api, ordem["id"], 4)
    primeiro = _enviar(
        api,
        "/relatorios/vendas-dia",
        {
            "data": ontem,
            "linhas": [
                {"produto_id": pao["id"], "vendido": "2", "preco": "1.50"},
                {"produto_id": bolo["id"], "vendido": "1", "preco": "8"},
            ],
        },
    )
    assert primeiro.status_code == 200, primeiro.text
    assert primeiro.json()["editavel"] is True and primeiro.json()["lancado_por"] == "Pessoa"
    assert {linha["produto_id"] for linha in primeiro.json()["linhas"] if linha["vendido"]} == {pao["id"], bolo["id"]}
    segundo = _enviar(
        api,
        "/relatorios/vendas-dia",
        {"data": ontem, "linhas": [{"produto_id": pao["id"], "vendido": "3.5", "preco": "1.50"}]},
    )
    assert segundo.status_code == 200
    assert [linha["vendido"] for linha in segundo.json()["linhas"] if linha["produto_id"] == pao["id"]] == ["3.500"]
    assert all(linha["vendido"] is None for linha in segundo.json()["linhas"] if linha["produto_id"] == bolo["id"])
    for ruim in ("1e2", "-1", "0.955"):
        recusa = _enviar(
            api, "/relatorios/vendas-dia", {"data": ontem, "linhas": [{"produto_id": pao["id"], "vendido": "1", "preco": ruim}]}
        )
        assert recusa.status_code == 422, ruim
    limpo = _enviar(api, "/relatorios/vendas-dia", {"data": ontem, "linhas": []})
    assert limpo.status_code == 200
    assert limpo.json()["lancado_por"] is None
    assert all(linha["vendido"] is None for linha in limpo.json()["linhas"])

    with TestClient(create_app(), base_url="http://testserver") as cliente_loja:
        loja = _api(cliente_loja, "loja-08", org="com-loja-08", fonte_loja=True)
        produto = _produto(loja, "Pão da loja")
        recusa_loja = _enviar(
            loja,
            "/relatorios/vendas-dia",
            {"data": ontem, "linhas": [{"produto_id": produto["id"], "vendido": "1", "preco": "1"}]},
        )
        assert recusa_loja.status_code == 409
        resumo = loja.get("/relatorios/resumo").json()
        assert resumo["vendas"] is None and resumo["destaques"]["vendido"] is None

    with TestClient(create_app(), base_url="http://testserver") as cliente_leitura:
        leitura = _api(cliente_leitura, "leitura-08", papel="somente_leitura")
        assert leitura.get("/relatorios/resumo").status_code == 200
        assert _enviar(leitura, "/relatorios/vendas-dia", {"data": ontem, "linhas": []}).status_code == 403
