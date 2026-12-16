"""RECIPO-07: concluir a ordem e o estoque mínimo. Não mexe em movimento nem lote."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from app.db.escopo import ativar_escopo
from app.db.session import get_engine
from app.domain.producao import calcular_foto, consumo_base
from app.main import create_app
from app.models.estoque import Ingrediente
from app.models.produtos import Produto
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from tests.conftest import entrar
from tests.test_comanda_014c import _perdas
from tests.test_estoque import Api, farinha
from tests.test_producao_014 import _vincular
from tests.test_receitas import _produto, _put


def _api(client, usuario="padeiro-07", **opcoes):
    return Api(client, entrar(client, usuario, "dono", **opcoes))


def _publicar(api, produto_id, linhas, **extra):
    corpo = {"rendimento_quantidade": 1, "rendimento_unidade": "un"}
    corpo.update(extra)
    corpo["linhas"] = linhas
    salvo = _put(api, produto_id, **corpo)
    assert salvo.status_code == 200, salvo.text
    publicada = api.post(f"/receitas/{produto_id}/publicar", {"confirmar_sem_fermento": True})
    assert publicada.status_code == 200, publicada.text


def _hoje(api) -> date:
    return date.fromisoformat(api.get("/producao").json()["hoje"])


def _manha(api):
    return next(item for item in api.get("/producao/fornadas").json()["fornadas"] if item["nome"] == "Manhã 05:00")


def _programar(api, produto_id, quantidade, inicio, fim, fornada_id):
    dias = list(range(7))
    resposta = api.post(
        "/producao/programacoes",
        {
            "produto_id": produto_id,
            "quantidade_por_fornada": quantidade,
            "fornada_ids": [fornada_id],
            "dias_semana": dias,
            "inicio": inicio.isoformat(),
            "fim": fim.isoformat(),
            "ativa": True,
        },
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def _sessao(produto_id: str) -> Session:
    sessao = Session(get_engine(), expire_on_commit=False)
    produto = sessao.get(Produto, UUID(produto_id))
    assert produto is not None
    ativar_escopo(sessao, produto.organizacao_id)
    return sessao


def _ledger():
    with get_engine().begin() as conn:
        movimentos = conn.execute(
            text("SELECT count(*)::int, coalesce(sum(quantidade_base), 0) FROM movimentos")
        ).one()
        lotes = conn.execute(text("SELECT count(*)::int FROM lotes")).one()
    return movimentos[0], Decimal(movimentos[1]), lotes[0]


def _sem_peso(produto_id: str) -> None:
    """Tira o peso calculado para a foto sair pela quantidade de unidades."""
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE receitas SET peso_unidade_g = NULL WHERE produto_id = :id"),
            {"id": produto_id},
        )
        conn.execute(
            text(
                "UPDATE receita_versoes SET peso_unidade_g = NULL "
                "WHERE receita_id IN (SELECT id FROM receitas WHERE produto_id = :id)"
            ),
            {"id": produto_id},
        )


def _peso(produto_id: str, peso: int = 568) -> None:
    """Peso e perdas na receita, depois da publicação. A versão fica sem peso para a foto usar a receita."""
    _perdas(produto_id)
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE receitas SET peso_unidade_g = :peso WHERE produto_id = :id"),
            {"peso": peso, "id": produto_id},
        )
        conn.execute(
            text(
                "UPDATE receita_versoes SET peso_unidade_g = NULL "
                "WHERE receita_id IN (SELECT id FROM receitas WHERE produto_id = :id)"
            ),
            {"id": produto_id},
        )


def _linha(api, nome):
    for item in api.get("/ingredientes").json()["ingredientes"]:
        if item["nome"] == nome:
            return item
    raise AssertionError(nome)


def test_comanda_bate_com_o_consumo_em_gramas(client):
    """Produto só com ingredientes em g e fator de correção 1: consumo = quantidade_g da foto."""
    api = _api(client, "padeiro-comanda-07")
    farinha = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    sal = api.ingrediente("Sal", "g", "Sal e temperos")
    pao = _produto(api, "Pão da comanda")
    _publicar(
        api,
        pao["id"],
        [
            {"ingrediente_id": farinha, "quantidade": 700, "unidade": "g"},
            {"ingrediente_id": sal, "quantidade": 14, "unidade": "g"},
        ],
    )
    _peso(pao["id"])
    with _sessao(pao["id"]) as db:
        foto = calcular_foto(db, UUID(pao["id"]), 4)
        consumo, avisos = consumo_base(db, UUID(pao["id"]), 4)
        por_nome = {ing.nome: ing.id for ing in db.scalars(select(Ingrediente))}
    assert avisos == []
    assert foto["fator"] is not None
    divergencias = []
    for linha in foto["linhas"]:
        ingrediente_id = por_nome[linha["nome"]]
        foto_q = Decimal(linha["quantidade_g"])
        conta = consumo.get(ingrediente_id)
        if conta != foto_q:
            divergencias.append((linha["nome"], str(foto_q), str(conta), foto["fator"]))
    if divergencias:
        pytest.fail(f"consumo não bate com a comanda: {divergencias}")


def test_calcular_foto_de_tres_produtos_nao_muda(client):
    api = _api(client, "padeiro-foto-07")
    farinha = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    sem = _produto(api, "Pão sem ficha")
    seco = _produto(api, "Pão seco")
    _publicar(api, seco["id"], [{"ingrediente_id": farinha, "quantidade": 500, "unidade": "g"}])
    _sem_peso(seco["id"])
    com_peso = _produto(api, "Pão com peso")
    _publicar(
        api,
        com_peso["id"],
        [{"ingrediente_id": farinha, "quantidade": 500, "unidade": "g"}],
    )
    _peso(com_peso["id"], 400)
    with _sessao(seco["id"]) as db:
        vazia = calcular_foto(db, UUID(sem["id"]), 3)
        simples = calcular_foto(db, UUID(seco["id"]), 3)
        pesada = calcular_foto(db, UUID(com_peso["id"]), 3)
        de_novo = calcular_foto(db, UUID(com_peso["id"]), 3)
    assert vazia["fator"] is None and vazia["sem_receita"] is True
    assert simples["fator"] == "3"
    assert Decimal(simples["linhas"][0]["quantidade_g"]) == Decimal(500) * 3
    assert pesada["fator"] is not None and Decimal(pesada["fator"]) != Decimal(3)
    assert pesada == de_novo
    assert Decimal(pesada["linhas"][0]["quantidade_g"]) == Decimal(500) * Decimal(pesada["fator"])


def test_ovo_entra_inoculo_e_agua_ficam_de_fora(client):
    api = _api(client, "padeiro-ovo-07")
    farinha = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    ovo = api.ingrediente("Ovo", "un", "Outros")
    agua = api.ingrediente("Água", "g", "Líquidos")
    massa = _produto(
        api,
        "Massa de bolo",
        uso_venda=True,
        uso_componente=True,
        cultura_viva=True,
        unidade_venda="un",
        confirmado_inexistente=True,
    )
    _publicar(
        api,
        massa["id"],
        [
            {"ingrediente_id": farinha, "quantidade": 100, "unidade": "g"},
            {"ingrediente_id": ovo, "quantidade": 2, "unidade": "un"},
            {"ingrediente_id": agua, "quantidade": 50, "unidade": "g"},
            {"ingrediente_id": massa["ingrediente_id"], "quantidade": 10, "unidade": "g", "funcao": "inoculo"},
        ],
    )
    _sem_peso(massa["id"])
    bolo = _produto(api, "Bolo")
    _publicar(
        api,
        bolo["id"],
        [{"ingrediente_id": massa["ingrediente_id"], "quantidade": 160, "unidade": "g"}],
    )
    _sem_peso(bolo["id"])
    with _sessao(bolo["id"]) as db:
        consumo, avisos = consumo_base(db, UUID(bolo["id"]), 1)
        nomes = {str(ing.id): ing.nome for ing in db.scalars(select(Ingrediente))}
    assert avisos == []
    por_nome = {nomes[str(chave)]: valor for chave, valor in consumo.items()}
    assert por_nome == {"Farinha de trigo": Decimal(100), "Ovo": Decimal(2)}
    assert "Água" not in por_nome


def test_falta_de_conversao_avisa_e_a_lista_segue(client):
    api = _api(client, "padeiro-conv-07")
    farinha = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    calda = _produto(
        api,
        "Calda",
        uso_venda=True,
        uso_componente=True,
        unidade_venda="un",
        unidade_base="ml",
        confirmado_inexistente=True,
    )
    bolo = _produto(api, "Bolo de calda")
    _publicar(
        api,
        bolo["id"],
        [
            {"ingrediente_id": farinha, "quantidade": 100, "unidade": "g"},
            {"ingrediente_id": calda["ingrediente_id"], "quantidade": 100, "unidade": "ml"},
        ],
    )
    amanha = _hoje(api) + timedelta(days=1)
    _programar(api, bolo["id"], 1, amanha, amanha, _manha(api)["id"])
    lista = api.get("/ingredientes")
    assert lista.status_code == 200, lista.text
    calda_linha = _linha(api, "Calda")
    detalhe = api.get(f"/ingredientes/{calda['ingrediente_id']}")
    assert detalhe.status_code == 200, detalhe.text
    assert detalhe.json()["minimo_avisos"] == ["Calda: falta a conversão de ml para g"]
    farinha_detalhe = api.get(f"/ingredientes/{farinha}")
    assert "Calda: falta a conversão de ml para g" not in farinha_detalhe.json()["minimo_avisos"]
    assert Decimal(farinha_detalhe.json()["minimo_calculado"]) == Decimal(100)
    assert calda_linha["minimo"] is None


def test_decimal_sem_perda_e_minimo_de_7_e_de_3(client):
    api = _api(client, "padeiro-min-07")
    farinha = api.ingrediente("Farinha fina", "g", "Farinhas")
    sal = api.ingrediente("Sal fino", "g", "Sal e temperos")
    miudo = _produto(api, "Pão miúdo")
    _publicar(api, miudo["id"], [{"ingrediente_id": farinha, "quantidade": 100, "unidade": "g"}])
    with get_engine().begin() as conn:
        conn.execute(
            text(
                """
                UPDATE receita_versoes
                SET linhas = (
                    SELECT json_agg(
                        CASE WHEN ordinalidade = 1
                        THEN jsonb_set(item::jsonb, '{quantidade}', '0.333333')::json
                        ELSE item END
                        ORDER BY ordinalidade
                    )
                    FROM json_array_elements(linhas) WITH ORDINALITY AS t(item, ordinalidade)
                )
                WHERE receita_id IN (SELECT id FROM receitas WHERE produto_id = :id)
                """
            ),
            {"id": miudo["id"]},
        )
    _sem_peso(miudo["id"])
    with _sessao(miudo["id"]) as db:
        consumo, avisos = consumo_base(db, UUID(miudo["id"]), 3)
    assert avisos == []
    assert consumo[UUID(farinha)] == Decimal("0.999999")

    pao = _produto(api, "Pão do prazo")
    _publicar(
        api,
        pao["id"],
        [
            {"ingrediente_id": farinha, "quantidade": 100, "unidade": "g"},
            {"ingrediente_id": sal, "quantidade": 10, "unidade": "g"},
        ],
    )
    _sem_peso(pao["id"])
    hoje = _hoje(api)
    amanha = hoje + timedelta(days=1)
    _programar(api, pao["id"], 2, amanha, amanha + timedelta(days=6), _manha(api)["id"])
    gravado = api.c.put(
        f"/api/v1/ingredientes/{farinha}/reposicao",
        json={"reposicao_dias": 3, "minimo_manual": None},
        headers=api.h,
    )
    assert gravado.status_code == 200, gravado.text
    corpo = gravado.json()
    assert corpo["reposicao_dias"] == 3
    assert corpo["reposicao_dias_padrao"] == 7
    assert Decimal(corpo["minimo_calculado"]) == Decimal(600)
    assert Decimal(corpo["consumo_diario"]) == Decimal(200)
    sal_detalhe = api.get(f"/ingredientes/{sal}").json()
    assert sal_detalhe["reposicao_dias"] is None
    assert Decimal(sal_detalhe["minimo_calculado"]) == Decimal(140)
    assert Decimal(sal_detalhe["consumo_diario"]) == Decimal(20)
    assert Decimal(_linha(api, "Farinha fina")["minimo"]) == Decimal(600)
    assert _linha(api, "Farinha fina")["abaixo_minimo"] is True

    manual = api.c.put(
        f"/api/v1/ingredientes/{farinha}/reposicao",
        json={"reposicao_dias": 3, "minimo_manual": "50"},
        headers=api.h,
    )
    assert manual.status_code == 200, manual.text
    assert Decimal(manual.json()["minimo_manual"]) == Decimal(50)
    assert Decimal(manual.json()["minimo_calculado"]) == Decimal(600)
    assert Decimal(manual.json()["minimo"]) == Decimal(50)
    assert Decimal(_linha(api, "Farinha fina")["minimo"]) == Decimal(50)

    for corpo in (
        {"reposicao_dias": 0, "minimo_manual": None},
        {"reposicao_dias": 91, "minimo_manual": None},
        {"reposicao_dias": 7, "minimo_manual": "-1"},
        {"reposicao_dias": 7, "minimo_manual": "abc"},
        {"reposicao_dias": 7},
    ):
        ruim = api.c.put(f"/api/v1/ingredientes/{farinha}/reposicao", json=corpo, headers=api.h)
        assert ruim.status_code == 422, corpo


def test_concluir_lote_corrigir_e_recusar(client):
    api = _api(client)
    pao = _produto(api, "Pão avulso")
    hoje = _hoje(api)
    manha = _manha(api)
    ontem = hoje - timedelta(days=1)
    primeira = api.post(
        "/producao/ordens",
        {"data": ontem.isoformat(), "fornada_id": manha["id"], "produto_id": pao["id"], "unidades": 40, "observacao": "nota"},
    )
    segunda = api.post(
        "/producao/ordens",
        {"data": hoje.isoformat(), "fornada_id": manha["id"], "produto_id": pao["id"], "unidades": 10},
    )
    assert primeira.status_code == 201 and segunda.status_code == 201
    antes = _ledger()
    entrada = api.entrada([farinha()])
    assert entrada.status_code == 201, entrada.text
    com_estoque = _ledger()
    assert com_estoque[0] == antes[0] + 1
    concluida = api.post(
        "/producao/ordens/concluir",
        {
            "ordens": [
                {"id": primeira.json()["id"], "unidades_produzidas": 38, "observacao": "teste RECIPO-07"},
                {"id": segunda.json()["id"], "unidades_produzidas": 10},
            ]
        },
    )
    assert concluida.status_code == 200, concluida.text
    ordens = {item["id"]: item for item in concluida.json()["ordens"]}
    assert ordens[primeira.json()["id"]]["situacao"] == "concluida"
    assert ordens[primeira.json()["id"]]["unidades_produzidas"] == 38
    assert ordens[primeira.json()["id"]]["observacao"] == "nota · teste RECIPO-07"
    assert ordens[primeira.json()["id"]]["concluida_em"]
    assert ordens[segunda.json()["id"]]["unidades_produzidas"] == 10
    assert ordens[segunda.json()["id"]]["unidades"] == 10
    assert _ledger() == com_estoque

    corrigida = api.post(
        "/producao/ordens/concluir",
        {"ordens": [{"id": primeira.json()["id"], "unidades_produzidas": 36, "observacao": "corrigido"}]},
    )
    assert corrigida.status_code == 200, corrigida.text
    assert corrigida.json()["ordens"][0]["unidades_produzidas"] == 36
    assert corrigida.json()["ordens"][0]["observacao"] == "nota · teste RECIPO-07 · corrigido"
    assert _ledger() == com_estoque

    tarde = next(item for item in api.get("/producao/fornadas").json()["fornadas"] if item["nome"] == "Tarde 13:00")
    cancelada = api.post(
        "/producao/ordens",
        {"data": ontem.isoformat(), "fornada_id": tarde["id"], "produto_id": pao["id"], "unidades": 4},
    )
    assert cancelada.status_code == 201, cancelada.text
    assert api.post(f"/producao/ordens/{cancelada.json()['id']}/cancelar").status_code == 200
    recusada = api.post(
        "/producao/ordens/concluir",
        {"ordens": [{"id": cancelada.json()["id"], "unidades_produzidas": 4}]},
    )
    assert recusada.status_code == 422
    assert recusada.json()["detail"]["mensagem"] == "Ordem cancelada não pode ser concluída."

    futura = api.post(
        "/producao/ordens",
        {
            "data": (hoje + timedelta(days=1)).isoformat(),
            "fornada_id": tarde["id"],
            "produto_id": pao["id"],
            "unidades": 4,
        },
    )
    assert futura.status_code == 201, futura.text
    futuro = api.post(
        "/producao/ordens/concluir",
        {"ordens": [{"id": futura.json()["id"], "unidades_produzidas": 4}]},
    )
    assert futuro.status_code == 422
    assert futuro.json()["detail"]["mensagem"] == "Só dá para concluir ordens de hoje ou de dias anteriores."

    intacta = api.post(
        "/producao/ordens/concluir",
        {
            "ordens": [
                {"id": segunda.json()["id"], "unidades_produzidas": 9},
                {"id": cancelada.json()["id"], "unidades_produzidas": 1},
            ]
        },
    )
    assert intacta.status_code == 422
    ainda = api.get("/producao", de=hoje.isoformat(), ate=hoje.isoformat()).json()["ordens"]
    hoje_ordem = next(item for item in ainda if item["id"] == segunda.json()["id"])
    assert hoje_ordem["unidades_produzidas"] == 10

    editada = api.patch(f"/producao/ordens/{primeira.json()['id']}", {"unidades": 30})
    assert editada.status_code == 422
    assert editada.json()["detail"]["mensagem"] == "Ordem concluída não pode ser editada."
    trocada = api.patch(f"/producao/ordens/{primeira.json()['id']}", {"fornada_id": tarde["id"]})
    assert trocada.status_code == 422
    cancelar = api.post(f"/producao/ordens/{primeira.json()['id']}/cancelar")
    assert cancelar.status_code == 422
    assert cancelar.json()["detail"]["mensagem"] == "Ordem concluída não pode ser cancelada."


def test_outra_organizacao_nao_ve_a_ordem(client):
    a = Api(client, entrar(client, "dona-a-07", "dono", org="org-a-07"))
    pao = _produto(a, "Pão da A")
    hoje = _hoje(a)
    manha = _manha(a)
    ordem = a.post(
        "/producao/ordens",
        {"data": hoje.isoformat(), "fornada_id": manha["id"], "produto_id": pao["id"], "unidades": 5},
    )
    assert ordem.status_code == 201, ordem.text
    with TestClient(create_app(), base_url="http://testserver") as client_b:
        b = Api(client_b, entrar(client_b, "dono-b-07", "dono", org="org-b-07", fonte_loja=False))
        resposta = b.post(
            "/producao/ordens/concluir",
            {"ordens": [{"id": ordem.json()["id"], "unidades_produzidas": 5}]},
        )
    assert resposta.status_code == 404
    dela = a.get("/producao", de=hoje.isoformat(), ate=hoje.isoformat()).json()["ordens"]
    assert dela[0]["situacao"] == "planejada"
    assert dela[0]["unidades_produzidas"] is None


def test_garantir_ordens_e_trazer_loja_nao_mexem_na_concluida(client, loja):
    api = _api(client, "padeiro-loja-07")
    pao = _produto(api, "Pão da vitrine 07")
    hoje = _hoje(api)
    manha = _manha(api)
    programada = _programar(api, pao["id"], 20, hoje, hoje, manha["id"])
    ordem = next(
        item
        for item in api.get("/producao", de=hoje.isoformat(), ate=hoje.isoformat()).json()["ordens"]
        if item["produto_id"] == pao["id"] and item["origem"] == "programada"
    )
    concluida = api.post(
        "/producao/ordens/concluir",
        {"ordens": [{"id": ordem["id"], "unidades_produzidas": 18}]},
    )
    assert concluida.status_code == 200, concluida.text
    mudou = api.patch(
        f"/producao/programacoes/{programada['id']}",
        {
            "produto_id": pao["id"],
            "quantidade_por_fornada": 80,
            "fornada_ids": [manha["id"]],
            "dias_semana": [hoje.weekday()],
            "inicio": hoje.isoformat(),
            "fim": hoje.isoformat(),
            "ativa": True,
        },
    )
    assert mudou.status_code == 200, mudou.text
    depois = next(
        item
        for item in api.get("/producao", de=hoje.isoformat(), ate=hoje.isoformat()).json()["ordens"]
        if item["id"] == ordem["id"]
    )
    assert depois["unidades"] == 20
    assert depois["unidades_produzidas"] == 18
    assert depois["situacao"] == "concluida"

    base = loja.base("vitrine07")
    produto_loja, variantes = loja.produto("Pão da vitrine 07", base, [("Unidade", 1)])
    _vincular(pao["id"], produto_loja)
    pedido = loja.pedido("vitrine-07", "confirmed", hoje)
    loja.item(pedido, produto=produto_loja, variante=variantes[0], quantidade=6, unidades=6, base=base)
    trazido = api.post("/producao/trazer-loja", {"de": hoje.isoformat(), "ate": hoje.isoformat()})
    assert trazido.status_code == 200, trazido.text
    da_loja = next(
        item
        for item in api.get("/producao", de=hoje.isoformat(), ate=hoje.isoformat()).json()["ordens"]
        if item["origem"] == "loja"
    )
    assert da_loja["unidades"] == 6
    fechada = api.post(
        "/producao/ordens/concluir",
        {"ordens": [{"id": da_loja["id"], "unidades_produzidas": 6}]},
    )
    assert fechada.status_code == 200, fechada.text
    loja.item(pedido, produto=produto_loja, variante=variantes[0], quantidade=3, unidades=3, base=base)
    de_novo = api.post("/producao/trazer-loja", {"de": hoje.isoformat(), "ate": hoje.isoformat()})
    assert de_novo.status_code == 200, de_novo.text
    final = next(
        item
        for item in api.get("/producao", de=hoje.isoformat(), ate=hoje.isoformat()).json()["ordens"]
        if item["id"] == da_loja["id"]
    )
    assert final["unidades"] == 6
    assert final["unidades_produzidas"] == 6
    assert final["demanda_diferenca"] is None
    assert final["situacao"] == "concluida"


def test_leitura_nao_conclui_nem_grava_reposicao(client):
    dono = _api(client, "dono-leitura-07", org="org-leitura-07")
    farinha = dono.ingrediente("Farinha leitura", "g", "Farinhas")
    with TestClient(create_app(), base_url="http://testserver") as outro:
        leitura = Api(outro, entrar(outro, "leitura-07", "somente_leitura", org="org-leitura-07"))
        reposicao = leitura.c.put(
            f"/api/v1/ingredientes/{farinha}/reposicao",
            json={"reposicao_dias": 4, "minimo_manual": "1"},
            headers=leitura.h,
        )
        concluir = leitura.post(
            "/producao/ordens/concluir",
            {"ordens": [{"id": "00000000-0000-0000-0000-000000000001", "unidades_produzidas": 1}]},
        )
    assert reposicao.status_code == 403
    assert concluir.status_code == 403
