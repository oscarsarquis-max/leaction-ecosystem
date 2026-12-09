"""SPG2: o retrato da padaria leva plano e contagens, nunca o conteúdo."""

import json

from sqlalchemy.orm import Session

from app.db.session import get_engine
from app.models.organizacao import Organizacao
from app.models.produtos import Produto, Receita
from app.retrato_conta import CAMPOS, coletar, montar_retrato, sessao_retrato
from tests.conftest import criar_org


def _receita_de_venda(db: Session, org_id, nome: str) -> None:
    produto = Produto(
        organizacao_id=org_id,
        nome=nome,
        nome_normalizado=nome.lower(),
        modalidade="produzido",
        uso_venda=True,
        uso_componente=False,
        unidade_venda="un",
        ativo=True,
    )
    db.add(produto)
    db.flush()
    db.add(
        Receita(
            organizacao_id=org_id,
            produto_id=produto.id,
            situacao="publicada",
        )
    )


def test_retrato_separa_padaria_e_nao_leva_conteudo():
    org_a = criar_org("spg2-a", fonte_loja=False, plano="individual")
    org_b = criar_org("spg2-b", fonte_loja=False, plano="gratuito")
    with Session(get_engine()) as db:
        _receita_de_venda(db, org_a, "Pão secreto da casa")
        db.commit()
        a = db.get(Organizacao, org_a)
        b = db.get(Organizacao, org_b)
        retrato_a = montar_retrato(db, a)
        retrato_b = montar_retrato(db, b)

    assert set(retrato_a) == set(CAMPOS)
    assert retrato_a["receitas_ativas"] == 1
    assert retrato_b["receitas_ativas"] == 0
    assert retrato_a["plano"] == "individual"
    assert retrato_a["plano_pago"] is True
    assert retrato_a["limite_receitas"] == 20
    assert retrato_b["plano"] == "gratuito"
    assert retrato_b["plano_pago"] is False
    texto = json.dumps({"a": retrato_a, "b": retrato_b}, ensure_ascii=False)
    for proibido in ("Pão secreto", "custo", "preco", "ingrediente", "@"):
        assert proibido not in texto


def test_sessao_do_retrato_e_estavel_por_padaria():
    org = criar_org("spg2-sessao", fonte_loja=False, plano="casa")
    assert sessao_retrato(str(org)) == sessao_retrato(str(org))
    outra = criar_org("spg2-sessao-b", fonte_loja=False, plano="casa")
    assert sessao_retrato(str(org)) != sessao_retrato(str(outra))


def test_coleta_so_devolve_os_campos_do_retrato():
    criar_org("spg2-coleta", fonte_loja=False, plano="casa")
    with Session(get_engine()) as db:
        itens = coletar(db)
        db.rollback()
    assert itens
    for item in itens:
        assert set(item["dados"]) == set(CAMPOS)
        assert "email" not in json.dumps(item["dados"])
