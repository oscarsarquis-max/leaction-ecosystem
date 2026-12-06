"""HIDRA-02: teor de água na hidratação e a sugestão da TACO."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import select

from app.domain.hidratacao import Ponto, calcular, percentual
from app.domain.receitas import _medido
from app.models.estoque import ReferenciaUmidade
from app.models.produtos import Produto, ReceitaLinha
from tests.conftest import entrar
from tests.test_estoque import Api
from tests.test_receitas import _produto, _put

RAIZ = Path(__file__).resolve().parents[1]
CSV_TACO = RAIZ / "app" / "dados" / "taco_umidade.csv"
GABARITO = RAIZ / "tests" / "fixtures" / "hidra-gabarito-20261205.json"


@pytest.fixture()
def api(client):
    return Api(client, entrar(client, "padeiro", "dono"))


def _ponto(nome, quantidade, unidade="g", *, funcao="massa", produto_id=None, agua=False, farinha=False, pct=None):
    return Ponto(
        nome=nome,
        quantidade=Decimal(quantidade),
        unidade=unidade,
        funcao=funcao,
        produto_id=produto_id,
        eh_agua=agua,
        eh_farinha=farinha,
        agua_pct=None if pct is None else Decimal(pct),
    )


def test_csv_tem_597_linhas_e_os_seis_valores():
    linhas = list(csv.DictReader(CSV_TACO.open(encoding="utf-8")))
    assert len(linhas) == 597
    por = {int(item["numero"]): item for item in linhas}
    assert por[489]["descricao"] == "Ovo, de galinha, inteiro, cru"
    assert Decimal(por[489]["umidade_pct"]) == Decimal("75.6")
    assert por[448]["descricao"] == "Iogurte, natural"
    assert Decimal(por[448]["umidade_pct"]) == Decimal("90.0")
    assert por[449]["descricao"] == "Iogurte, natural, desnatado"
    assert Decimal(por[449]["umidade_pct"]) == Decimal("89.2")
    assert por[459]["descricao"] == "Leite, de vaca, integral, pó"
    assert Decimal(por[459]["umidade_pct"]) == Decimal("2.7")
    assert por[507]["descricao"] == "Mel, de abelha"
    assert Decimal(por[507]["umidade_pct"]) == Decimal("15.8")
    assert por[458]["descricao"] == "Leite, de vaca, integral"
    assert por[458]["umidade_pct"] == ""


def test_banco_carrega_a_taco_e_o_leite_uht(db):
    itens = list(db.scalars(select(ReferenciaUmidade)))
    assert len(itens) == 598
    por = {item.numero: item for item in itens if item.numero is not None}
    assert por[458].umidade_pct is None
    assert por[489].umidade_pct == Decimal("75.60")
    uht = next(item for item in itens if item.fonte == "TBCA-USP C0044G")
    assert uht.descricao == "Leite de vaca integral UHT"
    assert uht.umidade_pct == Decimal("86.70")
    assert uht.numero is None


def test_busca_das_sugestoes(api):
    def primeira(texto):
        resposta = api.get("/referencias/umidade", q=texto)
        assert resposta.status_code == 200, resposta.text
        corpo = resposta.json()
        assert isinstance(corpo, list)
        return corpo

    assert primeira("Ovos")[0]["numero"] == 489
    assert primeira("Leite em pó integral")[0]["numero"] == 459
    assert primeira("Iogurte natural")[0]["numero"] == 448
    assert primeira("Mel")[0]["numero"] == 507
    leite = primeira("Leite integral")[0]
    assert leite["fonte"] == "TBCA-USP C0044G"
    assert leite["descricao"] == "Leite de vaca integral UHT"
    assert leite["umidade_pct"] == "86.70"
    melhorador = primeira("Melhorador de farinha")
    assert all(item["descricao"] != "Mel, de abelha" for item in melhorador)
    assert len(primeira("Ovos")) <= 8


def test_agua_pct_com_tres_casas_recusa(api):
    ingrediente = api.ingrediente("Leite para validar", "g", "Laticínios")
    resposta = api.patch(f"/ingredientes/{ingrediente}", {"agua_pct": "75.605"})
    assert resposta.status_code == 422
    assert resposta.json()["detail"]["codigo"] == "agua_pct_invalida"


def test_float_da_copia_publicada_nao_perde_casa():
    original = Decimal("123456789.123")
    assert Decimal(str(float(original))) == original
    milesimo = Decimal("0.001")
    assert Decimal(str(float(milesimo))) == milesimo


def test_conta_a_mao_e_a_fronteira_do_half_up(api, db):
    farinha = api.ingrediente("Farinha hidra", "g", "Farinhas")
    agua = api.ingrediente("Água hidra", "g", "Líquidos")
    leite = api.ingrediente("Leite hidra", "g", "Laticínios")
    ovos = api.ingrediente("Ovos hidra", "g", "Ovos")
    traco = api.ingrediente("Traço hidra", "g", "Outros")
    assert api.patch(
        f"/ingredientes/{leite}", {"agua_pct": "86.70", "agua_fonte": "TBCA-USP C0044G"}
    ).status_code == 200
    assert api.patch(
        f"/ingredientes/{ovos}", {"agua_pct": "75.60", "agua_fonte": "TACO 4ª ed., nº 489"}
    ).status_code == 200
    assert api.patch(f"/ingredientes/{traco}", {"agua_pct": "50.00", "agua_fonte": "manual"}).status_code == 200
    pao = _produto(api, "Pão da conta")
    salvo = _put(
        api,
        pao["id"],
        linhas=[
            {"ingrediente_id": farinha, "quantidade": 1000, "unidade": "g"},
            {"ingrediente_id": agua, "quantidade": 500, "unidade": "g"},
            {"ingrediente_id": leite, "quantidade": 130, "unidade": "g"},
            {"ingrediente_id": ovos, "quantidade": 50, "unidade": "g"},
        ],
    )
    assert salvo.status_code == 200, salvo.text
    corpo = salvo.json()["hidratacao"]
    assert corpo["agua_g"] == float(Decimal("650.51"))
    assert corpo["percentual"] == float(Decimal("65.1"))
    assert corpo["percentual_so_agua"] == float(Decimal("50.0"))
    assert corpo["agua_so_agua_g"] == float(Decimal("500"))
    _soma_fecha(db, pao["id"])

    fronteira = _produto(api, "Pão da fronteira")
    salvo = _put(
        api,
        fronteira["id"],
        linhas=[
            {"ingrediente_id": farinha, "quantidade": 1000, "unidade": "g"},
            {"ingrediente_id": agua, "quantidade": 600, "unidade": "g"},
            {"ingrediente_id": traco, "quantidade": 1, "unidade": "g"},
        ],
    )
    assert salvo.status_code == 200, salvo.text
    assert salvo.json()["hidratacao"]["percentual"] == float(Decimal("60.1"))
    _soma_fecha(db, fronteira["id"])


def test_preparo_com_leite_e_inoculo_fecham_em_decimal(api, db):
    farinha = api.ingrediente("Farinha do preparo", "g", "Farinhas")
    agua = api.ingrediente("Água do preparo", "g", "Líquidos")
    leite = api.ingrediente("Leite do preparo", "g", "Laticínios")
    assert api.patch(f"/ingredientes/{leite}", {"agua_pct": "86.70", "agua_fonte": "manual"}).status_code == 200
    levain = _produto(api, "Levain com leite", uso_venda=False, uso_componente=True, cultura_viva=True)
    gravado = _put(
        api,
        levain["id"],
        linhas=[
            {"ingrediente_id": farinha, "quantidade": 200, "unidade": "g"},
            {"ingrediente_id": agua, "quantidade": 100, "unidade": "g"},
            {"ingrediente_id": leite, "quantidade": 100, "unidade": "g"},
        ],
    )
    assert gravado.status_code == 200, gravado.text
    assert api.post(f"/receitas/{levain['id']}/publicar").status_code == 200
    pao = _produto(api, "Massa hidra com inóculo", uso_venda=True, uso_componente=True, cultura_viva=True)
    salvo = _put(
        api,
        pao["id"],
        linhas=[
            {"ingrediente_id": farinha, "quantidade": 100, "unidade": "g"},
            {"ingrediente_id": levain["ingrediente_id"], "quantidade": 100, "unidade": "g"},
            {
                "ingrediente_id": pao["ingrediente_id"],
                "quantidade": 50,
                "unidade": "g",
                "funcao": "inoculo",
            },
        ],
    )
    assert salvo.status_code == 200, salvo.text
    medido = _soma_fecha(db, pao["id"])
    assert medido.agua > medido.so_agua
    tipos = {item["tipo"] for item in medido.origens}
    assert "preparo" in tipos
    assert "inoculo" in tipos


def test_linha_em_ml_com_teor_nao_entra_e_avisa(api):
    farinha = api.ingrediente("Farinha do aviso", "g", "Farinhas")
    leite = api.ingrediente("Leite em ml", "ml", "Laticínios")
    assert api.patch(f"/ingredientes/{leite}", {"agua_pct": "86.70", "agua_fonte": "manual"}).status_code == 200
    pao = _produto(api, "Pão com leite em ml")
    salvo = _put(
        api,
        pao["id"],
        linhas=[
            {"ingrediente_id": farinha, "quantidade": 100, "unidade": "g"},
            {"ingrediente_id": leite, "quantidade": 100, "unidade": "ml"},
        ],
    )
    assert salvo.status_code == 200, salvo.text
    corpo = salvo.json()
    assert corpo["hidratacao"]["agua_g"] == float(Decimal(0))
    codigos = {aviso["codigo"] for aviso in corpo["verificacoes"]["avisos"]}
    assert "agua_unidade_fora" in codigos


def test_gabarito_com_teor_vazio_repete_as_22_receitas():
    gabarito = json.loads(GABARITO.read_text(encoding="utf-8"))
    preparados = gabarito["preparados"]
    assert len(gabarito["receitas"]) == 22

    def resolver(produto_id):
        return [_ponto_da_fixture(item) for item in preparados.get(produto_id, [])]

    for receita in gabarito["receitas"]:
        pontos = [_ponto_da_fixture(item) for item in receita["linhas"]]
        medido = calcular(receita["produto_id"], pontos, resolver)
        _igual_ao_gabarito(receita, medido)
        assert sum((item["agua_g"] for item in medido.origens), Decimal(0)) == medido.agua


def _ponto_da_fixture(item: dict) -> Ponto:
    pct = item.get("agua_pct")
    return Ponto(
        nome=item["nome"],
        quantidade=Decimal(item["quantidade"]),
        unidade=item["unidade"],
        funcao=item.get("funcao") or "massa",
        produto_id=item.get("produto_id"),
        eh_agua=bool(item.get("eh_agua")),
        eh_farinha=bool(item.get("eh_farinha")),
        agua_pct=None if pct in (None, "") else Decimal(pct),
    )


def _igual_ao_gabarito(receita: dict, medido) -> None:
    assert medido.farinha == Decimal(receita["farinha_g"])
    assert medido.agua == Decimal(receita["agua_g"])
    if receita["percentual"] is None:
        assert percentual(medido.agua, medido.farinha) is None
        assert percentual(medido.so_agua, medido.farinha) is None
        return
    cheio = medido.agua / medido.farinha * Decimal(100)
    so = medido.so_agua / medido.farinha * Decimal(100)
    assert format(cheio, "f") == receita["percentual"]
    assert format(so, "f") == receita["percentual"]
    assert float(percentual(medido.agua, medido.farinha)) == receita["api"]["percentual"]
    assert float(percentual(medido.so_agua, medido.farinha)) == receita["api"]["percentual"]


def test_agua_papel_e_o_patch_devolvem_o_detalhe(api):
    agua = api.ingrediente("Água do papel", "g", "Líquidos")
    farinha = api.ingrediente("Farinha do papel", "g", "Farinhas")
    leite = api.ingrediente("Leite do papel", "g", "Laticínios")
    assert api.get(f"/ingredientes/{agua}").json()["agua_papel"] == "agua"
    assert api.get(f"/ingredientes/{farinha}").json()["agua_papel"] == "farinha"
    detalhe = api.get(f"/ingredientes/{leite}").json()
    assert detalhe["agua_papel"] is None
    assert detalhe["agua_pct"] is None
    gravado = api.patch(
        f"/ingredientes/{leite}", {"agua_pct": "86.70", "agua_fonte": "TBCA-USP C0044G"}
    )
    assert gravado.status_code == 200, gravado.text
    assert gravado.json()["agua_pct"] == "86.70"
    assert gravado.json()["agua_fonte"] == "TBCA-USP C0044G"
    assert gravado.json()["agua_sugerida"] is None
    limpo = api.patch(f"/ingredientes/{leite}", {"agua_pct": None, "agua_fonte": None})
    assert limpo.status_code == 200, limpo.text
    assert limpo.json()["agua_pct"] is None
    assert limpo.json()["agua_fonte"] is None
    preparo = _produto(api, "Preparo do papel", uso_venda=False, uso_componente=True)
    assert api.get(f"/ingredientes/{preparo['ingrediente_id']}").json()["agua_papel"] == "preparo"


def test_pendentes_exclui_zero_papel_e_repete(api, db):
    from app.domain.normalizacao import normalizar
    from app.models.estoque import ReferenciaUmidade

    zero = ReferenciaUmidade(
        descricao="Hidra seco absoluto",
        umidade_pct=Decimal("0.00"),
        numero=9000,
        fonte="TACO 4ª ed.",
        grupo="Teste",
        nome_normalizado=normalizar("Hidra seco absoluto"),
    )
    db.add(zero)
    db.commit()
    try:
        farinha = api.ingrediente("Farinha dos pendentes", "g", "Farinhas")
        agua = api.ingrediente("Água dos pendentes", "g", "Líquidos")
        ovos = api.ingrediente("Ovos", "g", "Ovos")
        seco = api.ingrediente("Hidra seco absoluto", "g", "Outros")
        preparo = _produto(api, "Levain dos pendentes", uso_venda=False, uso_componente=True)
        pao = _produto(api, "Pão dos pendentes")
        salvo = _put(
            api,
            pao["id"],
            linhas=[
                {"ingrediente_id": farinha, "quantidade": 1000, "unidade": "g"},
                {"ingrediente_id": ovos, "quantidade": 50, "unidade": "g"},
                {"ingrediente_id": agua, "quantidade": 500, "unidade": "g"},
                {"ingrediente_id": seco, "quantidade": 10, "unidade": "g"},
                {"ingrediente_id": preparo["ingrediente_id"], "quantidade": 20, "unidade": "g"},
                {"ingrediente_id": ovos, "quantidade": 10, "unidade": "g"},
            ],
        )
        assert salvo.status_code == 200, salvo.text
        pendentes = salvo.json()["hidratacao"]["pendentes"]
        assert [item["nome"] for item in pendentes] == ["Ovos"]
        assert pendentes[0]["ingrediente_id"] == ovos
        assert pendentes[0]["sugerida"]["numero"] == 489
        assert Decimal(pendentes[0]["sugerida"]["pct"]) > 0
        assert all(isinstance(item["agua_g"], float) for item in salvo.json()["hidratacao"]["origens"])
    finally:
        db.delete(zero)
        db.commit()


def test_busca_devolve_lista_com_teor_em_texto(api):
    resposta = api.get("/referencias/umidade", q="ovos")
    assert resposta.status_code == 200, resposta.text
    lista = resposta.json()
    assert isinstance(lista, list) and lista
    primeira = lista[0]
    assert set(primeira) == {"numero", "descricao", "umidade_pct", "fonte"}
    assert primeira["numero"] == 489
    assert primeira["umidade_pct"] == "75.60"
    assert primeira["fonte"] == "TACO 4ª ed."
    assert isinstance(primeira["umidade_pct"], str)


def _soma_fecha(db, produto_id: str):
    from app.models.produtos import Receita

    db.expire_all()
    produto = db.get(Produto, UUID(produto_id))
    receita = db.scalar(select(Receita).where(Receita.produto_id == produto.id))
    linhas = list(
        db.scalars(select(ReceitaLinha).where(ReceitaLinha.receita_id == receita.id).order_by(ReceitaLinha.ordem))
    )
    medido = _medido(db, produto, linhas)
    assert sum((item["agua_g"] for item in medido.origens), Decimal(0)) == medido.agua
    return medido
