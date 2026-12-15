"""Ficha técnica da versão publicada. Chama as contas que já existem; não as refaz."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.custos_preco import visao as visao_preco
from app.domain.errors import ErroDeDominio
from app.domain.estoque import carregar_visao
from app.domain.funcoes import esta_ligada
from app.domain.perdas import resolver_receita
from app.domain.receitas import (
    _calcular,
    _json_hidratacao,
    _medido,
    _num,
    _versao_publicada,
    custo_por_base,
    detalhe,
)
from app.domain.verificacoes import e_agua
from app.models.estoque import Entrada, EntradaLinha, Ingrediente, ItemEstoque, Lote
from app.models.organizacao import Organizacao
from app.models.produtos import Familia, Produto, Receita


def _exigir_ligada(db: Session, organizacao_id: UUID) -> None:
    if not esta_ligada(db, organizacao_id, "ficha_tecnica"):
        raise ErroDeDominio("ficha_desligada", "A ficha técnica não está ligada.", status=404)


def _familia(db: Session, produto: Produto) -> str | None:
    if produto.familia_id is None:
        return None
    familia = db.get(Familia, produto.familia_id)
    return familia.nome if familia else None


def _ultima_entrada(db: Session, ingrediente_ids: list[UUID]) -> str | None:
    if not ingrediente_ids:
        return None
    dia = db.scalar(
        select(Entrada.data)
        .join(EntradaLinha, EntradaLinha.entrada_id == Entrada.id)
        .join(Lote, Lote.id == EntradaLinha.lote_id)
        .join(ItemEstoque, ItemEstoque.id == EntradaLinha.item_id)
        .where(
            ItemEstoque.ingrediente_id.in_(ingrediente_ids),
            Lote.custo_unidade_base.is_not(None),
        )
        .order_by(Entrada.data.desc())
        .limit(1)
    )
    return dia.isoformat() if dia is not None else None


def _exibir_mil(db: Session, estoque, ingrediente: Ingrediente | None) -> float | None:
    """Custo da unidade base × 1000, só para mostrar em kg ou L."""
    if ingrediente is None or ingrediente.unidade_base not in ("g", "ml"):
        return None
    if e_agua(ingrediente.nome, ingrediente.categoria):
        return 0.0
    unitario = custo_por_base(db, estoque, ingrediente)
    if unitario is None:
        return None
    return float(unitario * Decimal(1000))


def _conta_da_versao(db: Session, produto: Produto, receita: Receita, versao) -> dict:
    """Rascunho por cima de uma versão já publicada: a conta usa a cópia publicada."""
    linhas = []
    for ordem, bruta in enumerate(versao.linhas or [], start=1):
        ing_id = bruta.get("ingrediente_id")
        linhas.append(
            SimpleNamespace(
                id=uuid4(),
                ingrediente_id=UUID(str(ing_id)) if ing_id else None,
                texto=bruta.get("texto"),
                quantidade=Decimal(str(bruta["quantidade"])),
                unidade=str(bruta.get("unidade") or "g"),
                ordem=ordem,
                observacao=bruta.get("observacao"),
                origem=bruta.get("origem") or "manual",
                faixa_min=None,
                faixa_max=None,
                funcao=bruta.get("funcao") or "massa",
            )
        )
    receita_calc = SimpleNamespace(
        id=receita.id,
        produto_id=receita.produto_id,
        rendimento_quantidade=versao.rendimento_quantidade,
        rendimento_unidade=versao.rendimento_unidade,
        perda_percentual=versao.perda_percentual
        if versao.perda_percentual is not None
        else Decimal(0),
        peso_unidade_g=versao.peso_unidade_g,
    )
    estoque = carregar_visao(db)
    conta = _calcular(db, estoque, receita_calc, linhas)  # type: ignore[arg-type]
    conta["perdas"] = resolver_receita(
        db, receita, familia_id=produto.familia_id, massa_total_g=conta["total_massa_g"]
    )
    conta["hidratacao"] = _json_hidratacao(_medido(db, produto, linhas))
    conta["rendimento_quantidade"] = _num(versao.rendimento_quantidade)
    conta["rendimento_unidade"] = versao.rendimento_unidade
    conta["peso_unidade_g"] = _num(versao.peso_unidade_g)
    conta["rendimento"] = None
    return conta


def numeros_publicados(db: Session, produto: Produto) -> dict | None:
    """Números da versão publicada. Com a receita publicada, são os do detalhe atual."""
    receita = db.scalar(select(Receita).where(Receita.produto_id == produto.id))
    if receita is None:
        return None
    versao = _versao_publicada(db, receita.id)
    if versao is None:
        return None
    conta = (
        detalhe(db, produto.id)
        if receita.situacao == "publicada"
        else _conta_da_versao(db, produto, receita, versao)
    )
    hid = conta.get("hidratacao") or None
    perdas = conta.get("perdas") or {}
    ids = []
    linhas = []
    for item in conta.get("linhas") or []:
        if item.get("ingrediente_id"):
            ids.append(UUID(str(item["ingrediente_id"])))
        linhas.append(
            {
                "ingrediente_id": item.get("ingrediente_id"),
                "ingrediente": item.get("nome"),
                "unidade": item.get("unidade"),
                "quantidade": item.get("quantidade"),
                "funcao": item.get("funcao"),
                "percentual_padeiro": item.get("percentual_padeiro"),
                "custo": item.get("custo"),
            }
        )
    publicada_em = versao.publicada_em
    return {
        "produto_id": str(produto.id),
        "produto": produto.nome,
        "familia": _familia(db, produto),
        "versao": versao.versao,
        "publicada_em": publicada_em.isoformat() if publicada_em is not None else None,
        "rendimento": conta.get("rendimento"),
        "rendimento_quantidade": conta.get("rendimento_quantidade"),
        "rendimento_unidade": conta.get("rendimento_unidade"),
        "ultima_entrada_custo": _ultima_entrada(db, ids),
        "tem_rascunho": receita.situacao != "publicada",
        "linhas": linhas,
        "massa_total_g": conta.get("total_massa_g"),
        "custo_ingredientes": conta.get("custo_total"),
        "custo_parcial": conta.get("custo_parcial"),
        "hidratacao": hid,
        "perdas": perdas,
        "peso_final_g": perdas.get("peso_final_g"),
        "unidades": perdas.get("unidades"),
        "peso_unidade_g": conta.get("peso_unidade_g"),
        "modo_fazer": list(versao.modo_fazer or []),
    }


def _preco_da_visao(db: Session, org: Organizacao, produto: Produto, loja: Session | None) -> dict:
    vista = visao_preco(
        db, org.id, loja, fonte_loja=bool(org.fonte_loja), incluir_id=produto.id
    )
    linha = next(
        (item for item in vista["produtos"] if item["produto_id"] == str(produto.id)),
        None,
    )
    if linha is None:
        return {
            "custos_unidade": {"custo_variavel": None, "rateio": None, "custo_total": None},
            "preco": {
                "regra": None,
                "origem": None,
                "sugerido": None,
                "loja": [],
                "preco_manual": None,
                "balcao": None,
            },
        }
    return {
        "custos_unidade": {
            "custo_variavel": linha["custo_variavel"],
            "rateio": linha["rateio"],
            "custo_total": linha["custo_total"],
        },
        "preco": {
            "regra": linha["regra"],
            "origem": linha["regra_origem"],
            "sugerido": linha["preco_sugerido"],
            "loja": linha["loja"],
            "preco_manual": linha["preco_manual"],
            "balcao": linha["preco_proprio"],
        },
    }


def listar(db: Session, organizacao_id: UUID) -> dict:
    _exigir_ligada(db, organizacao_id)
    produtos = db.scalars(
        select(Produto)
        .where(Produto.ativo.is_(True), Produto.modalidade == "produzido")
        .order_by(Produto.nome)
    )
    saida = []
    for produto in produtos:
        numeros = numeros_publicados(db, produto)
        if numeros is None:
            continue
        saida.append(
            {
                "id": numeros["produto_id"],
                "nome": numeros["produto"],
                "familia": numeros["familia"],
                "versao": numeros["versao"],
                "tem_rascunho": numeros["tem_rascunho"],
            }
        )
    return {"fichas": saida}


def obter(db: Session, org: Organizacao, produto_id: UUID, loja: Session | None) -> dict:
    _exigir_ligada(db, org.id)
    produto = db.get(Produto, produto_id)
    if produto is None or not produto.ativo or produto.modalidade != "produzido":
        raise ErroDeDominio("ficha_inexistente", "Esse produto produzido não existe.", status=404)
    numeros = numeros_publicados(db, produto)
    if numeros is None:
        raise ErroDeDominio("ficha_inexistente", "Esse produto não tem receita publicada.", status=404)
    estoque = carregar_visao(db)
    for linha in numeros["linhas"]:
        ing = None
        if linha.get("ingrediente_id"):
            ing = db.get(Ingrediente, UUID(str(linha["ingrediente_id"])))
        linha["custo_por_kg_ou_l"] = _exibir_mil(db, estoque, ing)
        del linha["ingrediente_id"]
    numeros.update(_preco_da_visao(db, org, produto, loja))
    return numeros
