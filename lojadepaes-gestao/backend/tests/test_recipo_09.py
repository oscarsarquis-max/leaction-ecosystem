"""RECIPO-09: relatório personalizado. Usa as contas do resumo, sem outra fórmula."""

import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from app.main import create_app
from fastapi.testclient import TestClient

from tests.test_estoque import farinha
from tests.test_receitas import _produto
from tests.test_recipo_07 import _hoje, _manha, _publicar, _sem_peso
from tests.test_recipo_08 import _api, _concluir, _enviar, _ordem, _sem_float, _tarde

EXEMPLO = Path(__file__).resolve().parents[2] / "frontend" / "src" / "relatorios" / "dados-modelo-exemplo.json"
CHAVES = {"modelo", "de", "ate", "hoje", "dia_aberto", "grupos", "total", "grafico", "avisos"}
MODELO = {"titulo", "periodicidade", "campos", "agrupar", "grafico", "papeis"}


def _modelo(**extra):
    corpo = {
        "titulo": "Fechamento",
        "periodicidade": "diaria",
        "campos": [
            {"id": "produzido", "grafico": False},
            {"id": "custo_ingredientes", "grafico": True},
            {"id": "vendido_valor", "grafico": True},
            {"id": "compras", "grafico": False},
        ],
        "agrupar": "nenhum",
        "grafico": "barras",
        "papeis": ["dono", "operador"],
    }
    corpo.update(extra)
    return corpo


def _criar(api, **extra):
    resposta = api.post("/relatorios/modelos", _modelo(**extra))
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _mensagem(resposta):
    return resposta.json()["detail"]["mensagem"]


def _contrato(corpo):
    assert set(corpo) == CHAVES
    assert set(corpo["modelo"]) >= MODELO
    assert set(corpo["modelo"]) <= MODELO | {"id"}
    for grupo in corpo["grupos"]:
        assert set(grupo) == {"chave", "nome", "linhas", "total"}
        for linha in grupo["linhas"]:
            assert set(linha) == {"data", "valores"}
    for ponto in corpo["grafico"]:
        assert set(ponto) == {"data", "valores"}
    _sem_float(corpo)


def test_exemplo_e_valido():
    exemplo = json.loads(EXEMPLO.read_text(encoding="utf-8"))
    _contrato(exemplo)
    assert exemplo["grupos"][0]["linhas"][-1]["valores"]["produzido"] is None
    assert exemplo["grafico"][-1]["valores"]["custo_ingredientes"] == "0"


def test_validacao_de_cada_regra(client):
    api = _api(client, "valida-09", org="org-valida-09")
    casos = [
        ({"titulo": "  "}, "Dê um título."),
        ({"titulo": "a" * 81}, "80 letras"),
        ({"campos": []}, "ao menos um campo"),
        ({"campos": [{"id": "produzido", "grafico": False}] * 11}, "até 10"),
        ({"campos": [{"id": "inventado", "grafico": False}]}, "não faz parte"),
        (
            {"campos": [{"id": "produzido", "grafico": False}, {"id": "produzido", "grafico": True}]},
            "duas vezes",
        ),
        ({"agrupar": "loja"}, "rede"),
        ({"agrupar": "familia", "campos": [{"id": "compras", "grafico": False}]}, "não se separa"),
        (
            {
                "campos": [
                    {"id": "custo_ingredientes", "grafico": True},
                    {"id": "produzido", "grafico": True},
                ]
            },
            "mesma unidade",
        ),
        (
            {
                "campos": [
                    {"id": "produzido", "grafico": True},
                    {"id": "planejado", "grafico": True},
                    {"id": "diferenca", "grafico": True},
                    {"id": "vendido_un", "grafico": True},
                    {"id": "sobra", "grafico": True},
                ]
            },
            "até 4",
        ),
        ({"papeis": []}, "quem vê"),
        ({"papeis": ["operador"]}, "dono sempre"),
        ({"periodicidade": "anual"}, "periodicidade"),
        ({"grafico": "pizza"}, "gráfico"),
    ]
    for extra, trecho in casos:
        resposta = api.post("/relatorios/modelos", _modelo(**extra))
        assert resposta.status_code == 422, extra
        assert trecho in _mensagem(resposta)


def test_permissoes_e_escopo(client):
    dono = _api(client, "dono-09", org="org-perm-09")
    modelo = _criar(dono, papeis=["dono"], titulo="Só o dono")
    with TestClient(create_app(), base_url="http://testserver") as outro:
        operador = _api(outro, "operador-09", papel="operador", org="org-perm-09")
        assert operador.post("/relatorios/modelos", _modelo()).status_code == 403
        assert operador.get(f"/relatorios/modelos/{modelo['id']}").status_code == 404
        assert operador.get("/relatorios/modelos").json()["modelos"] == []
        visto = _criar(dono, papeis=["dono", "operador"], titulo="A cozinha vê")
        leitura = operador.get(f"/relatorios/modelos/{visto['id']}")
        assert leitura.status_code == 200, leitura.text
        assert leitura.json()["editavel"] is False
        assert operador.c.put(
            f"/api/v1/relatorios/modelos/{visto['id']}", json=_modelo(), headers=operador.h
        ).status_code == 403
    with TestClient(create_app(), base_url="http://testserver") as alheia:
        outra = _api(alheia, "outra-09", org="outra-org-09")
        assert outra.get(f"/relatorios/modelos/{modelo['id']}").status_code == 404
        assert outra.get("/relatorios/modelos").json()["modelos"] == []
    editado = dono.c.put(
        f"/api/v1/relatorios/modelos/{modelo['id']}",
        json=_modelo(titulo="Renomeado", papeis=["dono"]),
        headers=dono.h,
    )
    assert editado.status_code == 200 and editado.json()["titulo"] == "Renomeado"
    apagado = dono.c.delete(f"/api/v1/relatorios/modelos/{modelo['id']}", headers=dono.h)
    assert apagado.status_code == 204
    assert dono.get(f"/relatorios/modelos/{modelo['id']}").status_code == 404
    assert all(item["id"] != modelo["id"] for item in dono.get("/relatorios/modelos").json()["modelos"])


def test_periodo_padrao_e_o_que_nao_casa(client):
    api = _api(client, "periodo-09", org="org-periodo-09")
    hoje = _hoje(api)
    ontem = hoje - timedelta(days=1)
    diaria = _criar(api, periodicidade="diaria", titulo="Do dia")
    padrao = api.get(f"/relatorios/modelos/{diaria['id']}/dados").json()
    _contrato(padrao)
    assert padrao["de"] == padrao["ate"] == ontem.isoformat()
    assert padrao["dia_aberto"] is False
    dois = api.get(
        f"/relatorios/modelos/{diaria['id']}/dados",
        de=(ontem - timedelta(days=1)).isoformat(),
        ate=ontem.isoformat(),
    )
    assert dois.status_code == 422 and "um dia" in _mensagem(dois)
    futuro = api.get(
        f"/relatorios/modelos/{diaria['id']}/dados",
        de=(hoje + timedelta(days=1)).isoformat(),
        ate=(hoje + timedelta(days=1)).isoformat(),
    )
    assert futuro.status_code == 422 and "futuro" in _mensagem(futuro)
    semanal = _criar(api, periodicidade="semanal", titulo="Da semana", agrupar="familia", campos=[
        {"id": "produzido", "grafico": False},
    ])
    segunda = hoje - timedelta(days=hoje.weekday())
    inicio = segunda - timedelta(days=7)
    fim = inicio + timedelta(days=6)
    semana = api.get(f"/relatorios/modelos/{semanal['id']}/dados").json()
    assert semana["de"] == inicio.isoformat() and semana["ate"] == fim.isoformat()
    torta = api.get(
        f"/relatorios/modelos/{semanal['id']}/dados",
        de=inicio.isoformat(),
        ate=(fim - timedelta(days=1)).isoformat(),
    )
    assert torta.status_code == 422 and "segunda" in _mensagem(torta)
    mensal = _criar(api, periodicidade="mensal", titulo="Do mês", campos=[{"id": "produzido", "grafico": False}])
    fechado = api.get(f"/relatorios/modelos/{mensal['id']}/dados").json()
    assert date.fromisoformat(fechado["de"]).day == 1
    assert fechado["de"][:7] != hoje.isoformat()[:7]
    meio = api.get(
        f"/relatorios/modelos/{mensal['id']}/dados",
        de=fechado["de"],
        ate=(date.fromisoformat(fechado["de"]) + timedelta(days=10)).isoformat(),
    )
    assert meio.status_code == 422 and "dia 1" in _mensagem(meio)
    livre = _criar(api, periodicidade="livre", titulo="Livre")
    longo = api.get(
        f"/relatorios/modelos/{livre['id']}/dados",
        de=(hoje - timedelta(days=93)).isoformat(),
        ate=hoje.isoformat(),
    )
    assert longo.status_code == 422 and "92" in _mensagem(longo)
    previa = api.post("/relatorios/modelos/previa", _modelo(periodicidade="semanal"))
    assert previa.status_code == 200, previa.text
    assert previa.json()["de"] == inicio.isoformat()
    assert "id" not in previa.json()["modelo"]
    titulos = [item["titulo"] for item in api.get("/relatorios/modelos").json()["modelos"]]
    assert "Fechamento" not in titulos


def test_dia_vazio_totais_e_o_resumo(client):
    api = _api(client, "conta-09", org="org-conta-09")
    hoje = _hoje(api)
    ontem = hoje - timedelta(days=1)
    ante = hoje - timedelta(days=2)
    assert api.entrada(
        [farinha(quantidade=1, unidade="kg", custo=None, valor_pago="12.50")],
        data=ontem.isoformat(),
    ).status_code == 201
    farinha_id = api.ingrediente("Farinha de trigo")
    sal = api.post("/familias", {"nome": "Pães de sal"}).json()
    doce = api.post("/familias", {"nome": "Doces"}).json()
    pao = _produto(api, "Pão da conta 09", familia_id=sal["id"])
    bolo = _produto(api, "Bolo da conta 09", familia_id=doce["id"])
    _publicar(api, pao["id"], [{"ingrediente_id": farinha_id, "quantidade": 100, "unidade": "g"}])
    _sem_peso(pao["id"])
    manha = _manha(api)["id"]
    feita = _ordem(api, pao["id"], 40, ontem, manha)
    _concluir(api, feita["id"], 38)
    _ordem(api, pao["id"], 10, ontem, _tarde(api)["id"])
    _ordem(api, bolo["id"], 4, ante, manha)
    assert _enviar(
        api,
        "/relatorios/vendas-dia",
        {"data": ontem.isoformat(), "linhas": [{"produto_id": pao["id"], "vendido": "20", "preco": "1.50"}]},
    ).status_code == 200
    assert _enviar(
        api,
        "/relatorios/vendas-dia",
        {"data": ante.isoformat(), "linhas": [{"produto_id": bolo["id"], "vendido": "3", "preco": "0.33"}]},
    ).status_code == 200

    modelo = _criar(api, periodicidade="livre", titulo="Contra o resumo")
    dados = api.get(
        f"/relatorios/modelos/{modelo['id']}/dados", de=ante.isoformat(), ate=ontem.isoformat()
    ).json()
    _contrato(dados)
    assert dados["grupos"][0]["chave"] == "total"
    por_dia = {linha["data"]: linha["valores"] for linha in dados["grupos"][0]["linhas"]}
    assert por_dia[ante.isoformat()]["produzido"] is None
    assert por_dia[ante.isoformat()]["custo_ingredientes"] is None
    assert por_dia[ante.isoformat()]["compras"] is None
    resumo = api.get("/relatorios/resumo", de=ontem.isoformat(), ate=ontem.isoformat()).json()
    dia = por_dia[ontem.isoformat()]
    assert Decimal(dia["produzido"]) == Decimal(resumo["destaques"]["produzido"])
    assert Decimal(dia["custo_ingredientes"]) == Decimal(resumo["consumo"]["total_custo"])
    assert dia["custo_ingredientes"] == resumo["consumo"]["total_custo"]
    assert Decimal(dia["vendido_valor"]) == Decimal(resumo["vendas"]["total"])
    assert Decimal(dia["compras"]) == Decimal(resumo["compras"]["total"])

    familias = _criar(
        api,
        titulo="Por família",
        periodicidade="livre",
        agrupar="familia",
        campos=[
            {"id": "produzido", "grafico": False},
            {"id": "vendido_valor", "grafico": True},
            {"id": "sobra", "grafico": False},
        ],
    )
    por_familia = api.get(
        f"/relatorios/modelos/{familias['id']}/dados", de=ante.isoformat(), ate=ontem.isoformat()
    ).json()
    soma = sum((Decimal(grupo["total"]["vendido_valor"]) for grupo in por_familia["grupos"]), Decimal(0))
    assert por_familia["total"]["vendido_valor"] == format(soma, "f")
    assert {grupo["nome"] for grupo in por_familia["grupos"]} == {"Pães de sal", "Doces"}
    paes = next(grupo for grupo in por_familia["grupos"] if grupo["nome"] == "Pães de sal")
    assert Decimal(paes["total"]["produzido"]) == Decimal(38)
    assert Decimal(paes["total"]["sobra"]) == Decimal(38) - Decimal(20)

    produtos = _criar(
        api,
        titulo="Por produto",
        periodicidade="livre",
        agrupar="produto",
        campos=[{"id": "produzido", "grafico": False}, {"id": "planejado", "grafico": False}],
    )
    por_produto = api.get(
        f"/relatorios/modelos/{produtos['id']}/dados", de=ontem.isoformat(), ate=ontem.isoformat()
    ).json()
    pao_grupo = next(grupo for grupo in por_produto["grupos"] if grupo["chave"] == pao["id"])
    assert Decimal(pao_grupo["total"]["planejado"]) == Decimal(50)
    assert Decimal(pao_grupo["total"]["produzido"]) == Decimal(38)

    fornadas = _criar(
        api,
        titulo="Por fornada",
        periodicidade="diaria",
        agrupar="fornada",
        campos=[
            {"id": "planejado", "grafico": False},
            {"id": "produzido", "grafico": True},
            {"id": "custo_ingredientes", "grafico": False},
        ],
    )
    por_fornada = api.get(
        f"/relatorios/modelos/{fornadas['id']}/dados", de=ontem.isoformat(), ate=ontem.isoformat()
    ).json()
    _contrato(por_fornada)
    planejado = sum((Decimal(grupo["total"]["planejado"]) for grupo in por_fornada["grupos"]), Decimal(0))
    produzido = sum(
        (Decimal(grupo["total"]["produzido"]) for grupo in por_fornada["grupos"] if grupo["total"]["produzido"]),
        Decimal(0),
    )
    assert planejado == Decimal(50)
    assert produzido == Decimal(resumo["destaques"]["produzido"])
    custos = [
        Decimal(grupo["total"]["custo_ingredientes"])
        for grupo in por_fornada["grupos"]
        if grupo["total"]["custo_ingredientes"]
    ]
    assert sum(custos, Decimal(0)) == Decimal(resumo["consumo"]["total_custo"])
    assert por_fornada["total"]["custo_ingredientes"] == format(sum(custos, Decimal(0)), "f")
