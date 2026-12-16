"""Resumo do dia ou do período. Lê ordens concluídas, vendas lançadas e a foto do estoque.

Não cria movimento e não altera lote. Com `fonte_loja`, as vendas ficam de fora: a Loja não é lida.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.escopo import ativar_escopo
from app.domain.errors import ErroDeDominio
from app.domain.estoque import carregar_visao
from app.domain.papeis import pode
from app.domain.producao import (
    _ROTULO_SITUACAO,
    apresentar_minimo,
    consumo_base,
    quadro_reposicao,
)
from app.domain.receitas import custo_por_base
from app.models.cadastros import Fornecedor
from app.models.estoque import Entrada, EntradaLinha, Ingrediente
from app.models.organizacao import Organizacao
from app.models.producao import Fornada, OrdemProducao
from app.models.produtos import Produto
from app.models.relatorios import VendaDia
from app.models.usuarios import Usuario

_DIAS_MAXIMO = 92
_DECIMAL = re.compile(r"^\d+(?:\.\d+)?$")
_AVISO_LOJA = "As vendas vêm da Loja e não se lançam aqui."


def _texto(valor: Decimal | None) -> str | None:
    if valor is None:
        return None
    return format(valor, "f")


def periodo(de: date | None, ate: date | None, hoje: date) -> tuple[date, date]:
    """Sem as duas datas, o resumo é de ontem. As duas juntas, no máximo 92 dias, até hoje."""
    if de is None and ate is None:
        ontem = hoje - timedelta(days=1)
        return ontem, ontem
    if de is None or ate is None:
        raise ErroDeDominio("periodo_incompleto", "Informe o início e o fim do período.")
    if de > ate:
        raise ErroDeDominio("periodo_invertido", "A data inicial é depois da final.")
    if de > hoje or ate > hoje:
        raise ErroDeDominio("periodo_futuro", "O período não pode incluir um dia futuro.")
    if (ate - de).days + 1 > _DIAS_MAXIMO:
        raise ErroDeDominio("periodo_longo", "O período não pode ter mais de 92 dias.")
    return de, ate


def _decimal(texto: object, *, casas: int, nome: str) -> Decimal:
    if not isinstance(texto, str) or _DECIMAL.fullmatch(texto) is None:
        raise ErroDeDominio(
            "decimal_invalido",
            f"O {nome} precisa ser um número decimal maior ou igual a zero, sem expoente.",
        )
    valor = Decimal(texto)
    expoente = valor.as_tuple().exponent
    if isinstance(expoente, int) and expoente < -casas:
        raise ErroDeDominio("decimal_invalido", f"O {nome} tem casas demais.")
    return valor


def _custo_ingrediente(db: Session, visao, ingrediente_id: UUID, cache: dict[UUID, Decimal | None]) -> Decimal | None:
    if ingrediente_id not in cache:
        ingrediente = db.get(Ingrediente, ingrediente_id)
        cache[ingrediente_id] = None if ingrediente is None else custo_por_base(db, visao, ingrediente)
    return cache[ingrediente_id]


def _valor_linha(linha: EntradaLinha) -> Decimal | None:
    if linha.valor_pago is not None:
        return Decimal(linha.valor_pago)
    if linha.valor_total is not None:
        return Decimal(linha.valor_total)
    return None


def resumo(
    db: Session,
    org: Organizacao,
    *,
    de: date,
    ate: date,
    hoje: date,
    fuso: str,
) -> dict:
    ativar_escopo(db, org.id)
    ordens = list(
        db.scalars(
            select(OrdemProducao).where(
                OrdemProducao.data >= de,
                OrdemProducao.data <= ate,
                OrdemProducao.situacao != "cancelada",
            )
        )
    )
    visao = carregar_visao(db)
    custos_cache: dict[UUID, Decimal | None] = {}
    fotos: dict[tuple, tuple] = {}
    por_produto: dict[UUID, list[OrdemProducao]] = {}
    for ordem in ordens:
        por_produto.setdefault(ordem.produto_id, []).append(ordem)

    itens = []
    pendentes = []
    consumo_qtd: dict[UUID, Decimal] = {}
    consumo_custo: dict[UUID, Decimal] = {}
    sem_custo: set[UUID] = set()
    avisos: list[str] = []
    vistos: set[str] = set()
    somas: list[Decimal] = []
    parcial_geral = False
    concluidas = 0

    for produto_id, grupo in por_produto.items():
        produto = db.get(Produto, produto_id)
        planejado = sum(ordem.unidades for ordem in grupo)
        feitas = [ordem for ordem in grupo if ordem.situacao == "concluida"]
        concluidas += len(feitas)
        produzido = sum(ordem.unidades_produzidas or 0 for ordem in feitas) if feitas else None
        diferenca = (
            sum((ordem.unidades_produzidas or 0) - ordem.unidades for ordem in feitas) if feitas else None
        )
        soma = Decimal(0)
        teve = False
        parcial = False
        for ordem in feitas:
            chave = (ordem.produto_id, ordem.unidades)
            if chave not in fotos:
                fotos[chave] = consumo_base(db, ordem.produto_id, ordem.unidades)
            consumo, textos = fotos[chave]
            for texto in textos:
                if texto not in vistos:
                    vistos.add(texto)
                    avisos.append(texto)
            for ingrediente_id, quantidade in consumo.items():
                custo = _custo_ingrediente(db, visao, ingrediente_id, custos_cache)
                consumo_qtd[ingrediente_id] = consumo_qtd.get(ingrediente_id, Decimal(0)) + quantidade
                if custo is None:
                    parcial = True
                    sem_custo.add(ingrediente_id)
                    continue
                parcela = quantidade * custo
                teve = True
                soma += parcela
                consumo_custo[ingrediente_id] = consumo_custo.get(ingrediente_id, Decimal(0)) + parcela
        if parcial:
            parcial_geral = True
        custo_texto = _texto(soma) if teve else None
        if teve:
            somas.append(soma)
        itens.append(
            {
                "produto_id": str(produto_id),
                "produto": produto.nome if produto else "",
                "planejado": planejado,
                "produzido": produzido,
                "diferenca": diferenca,
                "custo": custo_texto,
                "custo_unidade": _texto(soma / Decimal(produzido))
                if teve and produzido
                else None,
                "custo_parcial": parcial,
            }
        )
        for ordem in grupo:
            if ordem.situacao == "concluida":
                continue
            fornada = db.get(Fornada, ordem.fornada_id)
            pendentes.append(
                {
                    "ordem_id": str(ordem.id),
                    "data": ordem.data.isoformat(),
                    "fornada": fornada.nome if fornada else "",
                    "produto": produto.nome if produto else "",
                    "unidades": ordem.unidades,
                    "situacao_rotulo": _ROTULO_SITUACAO.get(ordem.situacao, ordem.situacao),
                }
            )

    itens.sort(key=lambda item: item["produto"].lower())
    pendentes.sort(key=lambda item: (item["data"], item["fornada"], item["produto"]))

    consumo_itens = []
    for ingrediente_id, quantidade in consumo_qtd.items():
        ingrediente = db.get(Ingrediente, ingrediente_id)
        consumo_itens.append(
            {
                "ingrediente_id": str(ingrediente_id),
                "nome": ingrediente.nome if ingrediente else "",
                "unidade_base": ingrediente.unidade_base if ingrediente else "",
                "quantidade": _texto(quantidade),
                "custo": None if ingrediente_id in sem_custo else _texto(consumo_custo.get(ingrediente_id, Decimal(0))),
            }
        )
    consumo_itens.sort(key=lambda item: item["nome"].lower())
    total_custo = _texto(sum(somas, Decimal(0))) if somas else None

    vendas = None if org.fonte_loja else _vendas(db, de, ate, {item["produto_id"]: item["produzido"] for item in itens})
    compras = _compras(db, de, ate)
    estoque = _estoque(db, visao, hoje)
    try:
        agora = datetime.now(ZoneInfo(fuso)).replace(microsecond=0)
    except Exception:
        agora = datetime.now(UTC).replace(microsecond=0)

    return {
        "de": de.isoformat(),
        "ate": ate.isoformat(),
        "hoje": hoje.isoformat(),
        "dia_aberto": ate == hoje,
        "organizacao": org.nome,
        "gerado_em": agora.isoformat(),
        "destaques": {
            "planejado": sum(item["planejado"] for item in itens),
            "produzido": sum(item["produzido"] or 0 for item in itens),
            "ordens_concluidas": concluidas,
            "ordens_pendentes": len(pendentes),
            "custo_producao": total_custo,
            "custo_parcial": parcial_geral,
            "vendido": None if vendas is None else vendas["total"],
            "compras": compras["total"],
            "abaixo_minimo": len(estoque["abaixo_minimo"]),
            "vencendo": len(estoque["vencendo"]),
        },
        "producao": {"itens": itens, "pendentes": pendentes},
        "consumo": {
            "itens": consumo_itens,
            "total_custo": total_custo,
            "custo_parcial": parcial_geral,
            "avisos": avisos,
        },
        "vendas": vendas,
        "compras": compras,
        "estoque": estoque,
        "avisos": [_AVISO_LOJA] if org.fonte_loja else [],
    }


def _vendas(db: Session, de: date, ate: date, produzido: dict[str, int | None]) -> dict:
    linhas = list(
        db.scalars(select(VendaDia).where(VendaDia.data >= de, VendaDia.data <= ate))
    )
    por_produto: dict[UUID, list[VendaDia]] = {}
    for linha in linhas:
        por_produto.setdefault(linha.produto_id, []).append(linha)
    itens = []
    total = Decimal(0)
    for produto_id, grupo in por_produto.items():
        produto = db.get(Produto, produto_id)
        vendido = sum((Decimal(linha.vendido) for linha in grupo), Decimal(0))
        valor = sum((Decimal(linha.vendido) * Decimal(linha.preco_unitario) for linha in grupo), Decimal(0))
        saiu = produzido.get(str(produto_id))
        itens.append(
            {
                "produto_id": str(produto_id),
                "produto": produto.nome if produto else "",
                "produzido": saiu,
                "vendido": _texto(vendido),
                "preco": _texto(valor / vendido) if vendido else "0",
                "valor": _texto(valor),
                "sobra": _texto(Decimal(saiu) - vendido) if saiu is not None else None,
            }
        )
        total += valor
    itens.sort(key=lambda item: item["produto"].lower())
    return {
        "dias_lancados": len({linha.data for linha in linhas}),
        "dias_no_periodo": (ate - de).days + 1,
        "itens": itens,
        "total": _texto(total) if linhas else None,
    }


def _compras(db: Session, de: date, ate: date) -> dict:
    entradas = list(
        db.scalars(
            select(Entrada).where(Entrada.data >= de, Entrada.data <= ate).order_by(Entrada.data, Entrada.criada_em)
        )
    )
    ids = [entrada.id for entrada in entradas]
    linhas = (
        list(db.scalars(select(EntradaLinha).where(EntradaLinha.entrada_id.in_(ids)))) if ids else []
    )
    por_entrada: dict[UUID, list[EntradaLinha]] = {}
    for linha in linhas:
        por_entrada.setdefault(linha.entrada_id, []).append(linha)
    itens = []
    total = Decimal(0)
    sem_valor = 0
    for entrada in entradas:
        grupo = por_entrada.get(entrada.id, [])
        valores = [valor for linha in grupo if (valor := _valor_linha(linha)) is not None]
        valor = sum(valores, Decimal(0)) if valores else None
        if valor is None:
            sem_valor += 1
        else:
            total += valor
        fornecedor = None
        if entrada.fornecedor_id is not None:
            cadastro = db.get(Fornecedor, entrada.fornecedor_id)
            fornecedor = cadastro.nome if cadastro else None
        if not fornecedor:
            fornecedor = (entrada.fornecedor or "").strip() or None
        itens.append(
            {
                "entrada_id": str(entrada.id),
                "data": entrada.data.isoformat(),
                "fornecedor": fornecedor,
                "linhas": len(grupo),
                "valor": _texto(valor),
            }
        )
    return {"itens": itens, "total": _texto(total) or "0", "sem_valor": sem_valor}


def _estoque(db: Session, visao, hoje: date) -> dict:
    quadro = quadro_reposicao(db, hoje)
    abaixo = []
    for ingrediente in visao.ingredientes.values():
        item = quadro.get(ingrediente.id) or {"total": Decimal(0), "avisos": []}
        saldo = visao.saldo_do_ingrediente(ingrediente.id)
        campos = apresentar_minimo(ingrediente, item["total"], saldo, item["avisos"])
        if not campos["abaixo_minimo"] or campos["minimo"] is None:
            continue
        abaixo.append(
            {
                "ingrediente_id": str(ingrediente.id),
                "nome": ingrediente.nome,
                "unidade_base": ingrediente.unidade_base,
                "saldo": _texto(saldo),
                "minimo": campos["minimo"],
            }
        )
    abaixo.sort(key=lambda item: item["nome"].lower())
    limite = hoje + timedelta(days=7)
    vencendo = []
    for lote in visao.lotes:
        validade = lote.lote.validade
        if lote.saldo <= 0 or validade is None or validade < hoje or validade > limite:
            continue
        ingrediente = lote.item.ingrediente_id
        dono = visao.ingredientes.get(ingrediente)
        vencendo.append(
            {
                "ingrediente_id": str(ingrediente),
                "nome": dono.nome if dono else "",
                "lote": lote.lote.codigo,
                "validade": validade.isoformat(),
                "saldo": _texto(lote.saldo),
                "unidade_base": dono.unidade_base if dono else "",
            }
        )
    vencendo.sort(key=lambda item: (item["validade"], item["nome"], item["lote"]))
    return {"abaixo_minimo": abaixo, "vencendo": vencendo}


def _nome_usuario(db: Session, usuario_id: UUID | None) -> str | None:
    if usuario_id is None:
        return None
    usuario = db.get(Usuario, usuario_id)
    return usuario.nome if usuario else None


def vendas_do_dia(db: Session, org: Organizacao, papel: str, dia: date, hoje: date) -> dict:
    if dia > hoje:
        raise ErroDeDominio("data_futura", "A data não pode ser futura.")
    ativar_escopo(db, org.id)
    ordens = list(
        db.scalars(
            select(OrdemProducao).where(
                OrdemProducao.data == dia,
                OrdemProducao.situacao == "concluida",
            )
        )
    )
    produzido: dict[UUID, int] = {}
    for ordem in ordens:
        produzido[ordem.produto_id] = produzido.get(ordem.produto_id, 0) + (ordem.unidades_produzidas or 0)
    lancadas = list(db.scalars(select(VendaDia).where(VendaDia.data == dia)))
    por_id = {linha.produto_id: linha for linha in lancadas}
    ids = set(produzido) | set(por_id)
    linhas = []
    for produto_id in ids:
        produto = db.get(Produto, produto_id)
        venda = por_id.get(produto_id)
        linhas.append(
            {
                "produto_id": str(produto_id),
                "produto": produto.nome if produto else "",
                "produzido": produzido.get(produto_id),
                "vendido": _texto(Decimal(venda.vendido)) if venda else None,
                "preco": _texto(Decimal(venda.preco_unitario)) if venda else None,
                "preco_sugerido": _texto(Decimal(produto.preco_manual))
                if produto is not None and produto.preco_manual is not None
                else None,
            }
        )
    linhas.sort(key=lambda item: item["produto"].lower())
    recente = max(lancadas, key=lambda linha: linha.atualizado_em) if lancadas else None
    return {
        "data": dia.isoformat(),
        "editavel": pode(papel, "lancar"),
        "lancado_por": _nome_usuario(db, recente.lancado_por) if recente else None,
        "lancado_em": recente.atualizado_em.isoformat() if recente and recente.atualizado_em else None,
        "linhas": linhas,
    }


def salvar_vendas_dia(
    db: Session,
    org: Organizacao,
    papel: str,
    usuario_id: UUID,
    dia: date,
    hoje: date,
    linhas: list[dict],
) -> dict:
    if org.fonte_loja:
        raise ErroDeDominio("fonte_loja", "Esta padaria recebe as vendas da Loja.", status=409)
    if dia > hoje:
        raise ErroDeDominio("data_futura", "A data não pode ser futura.")
    ativar_escopo(db, org.id)
    prontas: list[tuple[UUID, Decimal, Decimal]] = []
    vistos: set[UUID] = set()
    for linha in linhas:
        produto_id = UUID(str(linha["produto_id"]))
        if produto_id in vistos:
            raise ErroDeDominio("produto_repetido", "O produto aparece duas vezes.")
        vistos.add(produto_id)
        produto = db.get(Produto, produto_id)
        if produto is None:
            raise ErroDeDominio("produto_inexistente", "Esse produto não existe.", status=404)
        prontas.append(
            (
                produto_id,
                _decimal(linha.get("vendido"), casas=3, nome="vendido"),
                _decimal(linha.get("preco"), casas=2, nome="preço"),
            )
        )
    agora = datetime.now(UTC)
    for antiga in list(db.scalars(select(VendaDia).where(VendaDia.data == dia))):
        db.delete(antiga)
    db.flush()
    for produto_id, vendido, preco in prontas:
        db.add(
            VendaDia(
                organizacao_id=org.id,
                data=dia,
                produto_id=produto_id,
                vendido=vendido,
                preco_unitario=preco,
                lancado_por=usuario_id,
                atualizado_em=agora,
            )
        )
    db.flush()
    return vendas_do_dia(db, org, papel, dia, hoje)
