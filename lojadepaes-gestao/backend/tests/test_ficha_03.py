"""FICHA-03: perda de processo separada da sobra, e a massa da Produção na variação."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.escopo import ativar_escopo
from app.db.session import get_engine
from app.domain.perdas import massa_necessaria
from app.models.organizacao import Organizacao
from app.models.perdas import PerdaPadrao, PerdaReferencia

from tests.conftest import entrar
from tests.test_estoque import Api, farinha
from tests.test_ficha_01 import _igual, _ligar
from tests.test_receitas import _produto, _put


def _publicar_pao(api: Api, nome: str, **extra) -> dict:
    farinha_id = api.ingrediente("Farinha de trigo", "g", "Farinhas")
    assert api.entrada([farinha()]).status_code == 201
    pao = _produto(api, nome)
    corpo = {
        "linhas": [{"ingrediente_id": farinha_id, "quantidade": 8400, "unidade": "g"}],
        "modo_fazer": ["Misturar"],
    }
    corpo.update(extra)
    assert _put(api, pao["id"], **corpo).status_code == 200
    assert api.post(f"/receitas/{pao['id']}/publicar", {"confirmar_sem_fermento": True}).status_code == 200
    return pao


def test_perda_mais_sobra_mais_pecas_fecham_a_massa(client):
    api = Api(client, entrar(client, "padeiro", "dono"))
    pao = _publicar_pao(
        api,
        "Pão francês",
        peso_unidade_g="50",
        processo={"percentual": "5", "origem": "manual", "motivo": "padrão da casa"},
        coccao={"percentual": "14", "origem": "manual", "motivo": "padrão da casa"},
    )
    _ligar("loja")
    ficha = api.get(f"/fichas/{pao['id']}").json()
    rendimento = ficha["rendimento"]
    massa = Decimal(rendimento["massa_total_g"])
    perda = Decimal(rendimento["perda_processo_g"])
    sobra = Decimal(rendimento["sobra_g"])
    pecas = Decimal(rendimento["pecas"])
    cru = Decimal(rendimento["massa_peca_g"])
    assert perda + sobra + pecas * cru == massa
    assert Decimal(rendimento["perda_processo_pct"]) == Decimal(5)
    assert Decimal(rendimento["massa_dividir_g"]) == massa - perda

    pedido = 272
    escala = api.get(f"/fichas/{pao['id']}", pecas=pedido).json()["escala"]
    necessaria = massa_necessaria(pedido, Decimal("50"), Decimal("14"), Decimal("5"))
    assert escala["modo"] == "producao"
    assert Decimal(escala["massa_total_g"]) == necessaria
    assert Decimal(escala["massa_necessaria_g"]) == necessaria
    assert Decimal(escala["fator"]) == necessaria / massa


def test_pao_frances_com_pecas_informadas_zera_a_sobra(client):
    """136 peças e cru de 59 g arredondado: a sobra negativa era artefato, não massa faltando."""
    api = Api(client, entrar(client, "padeiro", "dono"))
    pao = _publicar_pao(
        api,
        "Pão francês",
        rendimento_quantidade=136,
        rendimento_unidade="un",
        processo={"percentual": "5", "origem": "manual", "motivo": "padrão da casa"},
        coccao={"percentual": "14", "origem": "manual", "motivo": "padrão da casa"},
    )
    _ligar("loja")
    rendimento = api.get(f"/fichas/{pao['id']}").json()["rendimento"]
    assert rendimento["sobra_g"] == "0"
    assert rendimento["pecas"] == 136
    peca = Decimal(rendimento["massa_peca_g"])
    dividir = Decimal(rendimento["massa_dividir_g"])
    perda = Decimal(rendimento["perda_processo_g"])
    massa = Decimal(rendimento["massa_total_g"])
    assert dividir == Decimal(7980)
    assert peca == dividir / Decimal(136)
    assert str(rendimento["massa_peca_g"]).startswith("58.676")
    assert perda + peca * Decimal(rendimento["pecas"]) == massa


def test_receita_sem_perdas_escala_proporcional(client):
    api = Api(client, entrar(client, "padeiro", "dono"))
    colunas = (
        "id", "tipo", "formato", "peso_min_g", "peso_max_g", "faixa_min", "faixa_max",
        "sugerido", "confianca", "fonte_id", "fonte_titulo", "fonte_url", "nota",
    )
    with Session(get_engine()) as sessao:
        org = sessao.scalar(select(Organizacao).where(Organizacao.nome_curto == "loja"))
        ativar_escopo(sessao, org.id)
        copias = [
            {coluna: getattr(linha, coluna) for coluna in colunas}
            for linha in sessao.scalars(select(PerdaReferencia))
        ]
        sessao.query(PerdaPadrao).delete(synchronize_session=False)
        sessao.query(PerdaReferencia).delete(synchronize_session=False)
        sessao.commit()
    try:
        pao = _publicar_pao(api, "Pão sem perda", rendimento_quantidade=10, rendimento_unidade="un")
        _ligar("loja")
        base = api.get(f"/fichas/{pao['id']}").json()
        assert base["rendimento"]["perda_processo_pct"] is None
        assert base["rendimento"]["perda_processo_g"] is None
        assert base["rendimento"]["massa_dividir_g"] is None
        assert base["rendimento"]["sobra_g"] is None
        escala = api.get(f"/fichas/{pao['id']}", pecas=24).json()["escala"]
        assert escala["modo"] == "proporcional"
        assert escala["massa_necessaria_g"] is None
        assert Decimal(escala["fator"]) == Decimal("2.4")
        assert Decimal(escala["massa_total_g"]) == Decimal(base["rendimento"]["massa_total_g"]) * Decimal("2.4")
    finally:
        with Session(get_engine()) as sessao:
            for copia in copias:
                if sessao.get(PerdaReferencia, copia["id"]) is None:
                    sessao.add(PerdaReferencia(**copia))
            sessao.commit()
