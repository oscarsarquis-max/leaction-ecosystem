"""Resumo do dia ou do período. Lê ordens concluídas, vendas lançadas e a foto do estoque.

Não cria movimento e não altera lote. Com `fonte_loja`, as vendas ficam de fora: a Loja não é lida.
"""

from __future__ import annotations

import calendar
import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4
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
from app.models.produtos import Familia, Produto
from app.models.relatorios import RelatorioModelo, VendaDia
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


def _ordens_do_periodo(db: Session, de: date, ate: date) -> list[OrdemProducao]:
    return list(
        db.scalars(
            select(OrdemProducao).where(
                OrdemProducao.data >= de,
                OrdemProducao.data <= ate,
                OrdemProducao.situacao != "cancelada",
            )
        )
    )


def _custo_de_ordem(
    db: Session,
    visao,
    fotos: dict,
    custos_cache: dict[UUID, Decimal | None],
    produto_id: UUID,
    unidades: int,
) -> tuple[list[tuple[UUID, Decimal, Decimal | None]], list[str], Decimal | None, bool]:
    """consumo_base(produto, unidades) × custo_por_base. A única conta do custo de uma ordem concluída."""
    chave = (produto_id, unidades)
    if chave not in fotos:
        fotos[chave] = consumo_base(db, produto_id, unidades)
    consumo, textos = fotos[chave]
    soma = Decimal(0)
    teve = False
    parcial = False
    parcelas: list[tuple[UUID, Decimal, Decimal | None]] = []
    for ingrediente_id, quantidade in consumo.items():
        custo = _custo_ingrediente(db, visao, ingrediente_id, custos_cache)
        if custo is None:
            parcial = True
            parcelas.append((ingrediente_id, quantidade, None))
            continue
        parcela = quantidade * custo
        teve = True
        soma += parcela
        parcelas.append((ingrediente_id, quantidade, parcela))
    return parcelas, textos, (soma if teve else None), parcial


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
    ordens = _ordens_do_periodo(db, de, ate)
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
            parcelas, textos, _, parcial_ordem = _custo_de_ordem(
                db, visao, fotos, custos_cache, ordem.produto_id, ordem.unidades
            )
            for texto in textos:
                if texto not in vistos:
                    vistos.add(texto)
                    avisos.append(texto)
            for ingrediente_id, quantidade, parcela in parcelas:
                consumo_qtd[ingrediente_id] = consumo_qtd.get(ingrediente_id, Decimal(0)) + quantidade
                if parcela is None:
                    parcial = True
                    sem_custo.add(ingrediente_id)
                    continue
                teve = True
                soma += parcela
                consumo_custo[ingrediente_id] = consumo_custo.get(ingrediente_id, Decimal(0)) + parcela
            if parcial_ordem:
                parcial = True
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


def _linhas_de_venda(db: Session, de: date, ate: date) -> list[tuple[VendaDia, Decimal, Decimal]]:
    """Cada lançamento vira (linha, vendido, vendido × preço). O resumo e o gerador usam esta conta."""
    saida = []
    for linha in db.scalars(select(VendaDia).where(VendaDia.data >= de, VendaDia.data <= ate)):
        vendido = Decimal(linha.vendido)
        saida.append((linha, vendido, vendido * Decimal(linha.preco_unitario)))
    return saida


def _vendas(db: Session, de: date, ate: date, produzido: dict[str, int | None]) -> dict:
    parcelas = _linhas_de_venda(db, de, ate)
    por_produto: dict[UUID, list[tuple[VendaDia, Decimal, Decimal]]] = {}
    for linha, vendido, valor in parcelas:
        por_produto.setdefault(linha.produto_id, []).append((linha, vendido, valor))
    itens = []
    total = Decimal(0)
    for produto_id, grupo in por_produto.items():
        produto = db.get(Produto, produto_id)
        vendido = sum((item[1] for item in grupo), Decimal(0))
        valor = sum((item[2] for item in grupo), Decimal(0))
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
        "dias_lancados": len({item[0].data for item in parcelas}),
        "dias_no_periodo": (ate - de).days + 1,
        "itens": itens,
        "total": _texto(total) if parcelas else None,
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
        raise ErroDeDominio("fonte_loja", "Este estabelecimento recebe as vendas da Loja.", status=409)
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


_CAMPOS = {
    "produzido": {"unidade": "un", "agrupa": {"nenhum", "familia", "produto", "fornada"}, "rotulo": "Produzido (un)"},
    "planejado": {"unidade": "un", "agrupa": {"nenhum", "familia", "produto", "fornada"}, "rotulo": "Planejado (un)"},
    "diferenca": {"unidade": "un", "agrupa": {"nenhum", "familia", "produto", "fornada"}, "rotulo": "Diferença (un)"},
    "custo_ingredientes": {
        "unidade": "R$",
        "agrupa": {"nenhum", "familia", "produto", "fornada"},
        "rotulo": "Custo dos ingredientes (R$)",
    },
    "vendido_valor": {"unidade": "R$", "agrupa": {"nenhum", "familia", "produto"}, "rotulo": "Vendido (R$)"},
    "vendido_un": {"unidade": "un", "agrupa": {"nenhum", "familia", "produto"}, "rotulo": "Vendido (un)"},
    "sobra": {"unidade": "un", "agrupa": {"nenhum", "familia", "produto"}, "rotulo": "Sobra (un)"},
    "compras": {"unidade": "R$", "agrupa": {"nenhum"}, "rotulo": "Compras (R$)"},
}
_AGRUPAR_ROTULO = {
    "nenhum": "sem agrupar",
    "familia": "família de produto",
    "produto": "produto",
    "fornada": "fornada",
    "loja": "loja",
}
_PAPEIS = ("dono", "operador", "somente_leitura")
_PERIODICIDADES = ("diaria", "semanal", "mensal", "livre")
_GRAFICOS = ("barras", "linha")
_VENDAS = {"vendido_valor", "vendido_un", "sobra"}


def validar_modelo(corpo: dict) -> dict:
    """A mesma régua de `problemas()` em modelos.ts, mais o que o catálogo exige no servidor."""
    if not isinstance(corpo, dict):
        raise ErroDeDominio("modelo_invalido", "O relatório veio num formato que não leio.")
    titulo = corpo.get("titulo")
    if not isinstance(titulo, str) or not titulo.strip():
        raise ErroDeDominio("modelo_invalido", "Dê um título.")
    titulo = titulo.strip()
    if len(titulo) > 80:
        raise ErroDeDominio("modelo_invalido", "O título vai até 80 letras.")
    periodicidade = corpo.get("periodicidade")
    if periodicidade not in _PERIODICIDADES:
        raise ErroDeDominio("modelo_invalido", "Essa periodicidade não existe.")
    agrupar = corpo.get("agrupar")
    if agrupar == "loja":
        raise ErroDeDominio(
            "modelo_invalido",
            "Agrupar por loja fica para quando as lojas da rede estiverem ligadas.",
        )
    if agrupar not in _AGRUPAR_ROTULO:
        raise ErroDeDominio("modelo_invalido", "Esse agrupamento não existe.")
    grafico = corpo.get("grafico")
    if grafico not in _GRAFICOS:
        raise ErroDeDominio("modelo_invalido", "Esse gráfico não existe.")
    campos = corpo.get("campos")
    if not isinstance(campos, list) or len(campos) == 0:
        raise ErroDeDominio("modelo_invalido", "Marque ao menos um campo.")
    if len(campos) > 10:
        raise ErroDeDominio("modelo_invalido", "Use até 10 campos.")
    prontos = []
    vistos: set[str] = set()
    for item in campos:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ErroDeDominio("modelo_invalido", "Esse campo não faz parte do relatório.")
        identificador = item["id"]
        if identificador not in _CAMPOS:
            raise ErroDeDominio("modelo_invalido", "Esse campo não faz parte do relatório.")
        if identificador in vistos:
            raise ErroDeDominio("modelo_invalido", "O campo aparece duas vezes.")
        vistos.add(identificador)
        if type(item.get("grafico")) is not bool:
            raise ErroDeDominio("modelo_invalido", "Marque se o campo entra no gráfico.")
        prontos.append({"id": identificador, "grafico": item["grafico"]})
    papeis = corpo.get("papeis")
    if not isinstance(papeis, list) or len(papeis) == 0:
        raise ErroDeDominio("modelo_invalido", "Escolha quem vê.")
    limpos: list[str] = []
    for papel in papeis:
        if papel not in _PAPEIS:
            raise ErroDeDominio("modelo_invalido", "Esse papel não existe.")
        if papel not in limpos:
            limpos.append(papel)
    if "dono" not in limpos:
        raise ErroDeDominio("modelo_invalido", "O dono sempre vê o relatório.")
    fora = [campo for campo in prontos if agrupar not in _CAMPOS[campo["id"]]["agrupa"]]
    if fora:
        nomes = ", ".join(_CAMPOS[campo["id"]]["rotulo"] for campo in fora)
        raise ErroDeDominio(
            "modelo_invalido",
            f"{nomes} não se separa por {_AGRUPAR_ROTULO[agrupar]}.",
        )
    no_grafico = [campo for campo in prontos if campo["grafico"]]
    if no_grafico:
        unidade = _CAMPOS[no_grafico[0]["id"]]["unidade"]
        if any(_CAMPOS[campo["id"]]["unidade"] != unidade for campo in no_grafico):
            raise ErroDeDominio("modelo_invalido", "O gráfico junta só campos da mesma unidade.")
        if len(no_grafico) > 4:
            raise ErroDeDominio("modelo_invalido", "O gráfico leva até 4 campos.")
    return {
        "titulo": titulo,
        "periodicidade": periodicidade,
        "campos": prontos,
        "agrupar": agrupar,
        "grafico": grafico,
        "papeis": limpos,
    }


def periodo_padrao(periodicidade: str, hoje: date) -> tuple[date, date]:
    """O último período fechado. A mesma conta de `periodoPadrao()`."""
    if periodicidade == "diaria":
        ontem = hoje - timedelta(days=1)
        return ontem, ontem
    if periodicidade == "semanal":
        segunda = hoje - timedelta(days=hoje.weekday())
        inicio = segunda - timedelta(days=7)
        return inicio, inicio + timedelta(days=6)
    if periodicidade == "mensal":
        fim = hoje.replace(day=1) - timedelta(days=1)
        return fim.replace(day=1), fim
    return hoje - timedelta(days=7), hoje - timedelta(days=1)


def periodo_do_modelo(
    periodicidade: str, de: date | None, ate: date | None, hoje: date
) -> tuple[date, date]:
    if de is None and ate is None:
        return periodo_padrao(periodicidade, hoje)
    if de is None or ate is None:
        raise ErroDeDominio("periodo_incompleto", "Informe o início e o fim do período.")
    if de > ate:
        raise ErroDeDominio("periodo_invertido", "A data inicial é depois da final.")
    if de > hoje or ate > hoje:
        raise ErroDeDominio("periodo_futuro", "O período não pode incluir um dia futuro.")
    if periodicidade == "diaria" and de != ate:
        raise ErroDeDominio("periodo_periodicidade", "O relatório diário pede um dia só.")
    if periodicidade == "semanal" and (de.weekday() != 0 or ate != de + timedelta(days=6)):
        raise ErroDeDominio("periodo_periodicidade", "A semana vai de segunda a domingo.")
    if periodicidade == "mensal":
        ultimo = date(de.year, de.month, calendar.monthrange(de.year, de.month)[1])
        if de.day != 1 or ate != ultimo:
            raise ErroDeDominio("periodo_periodicidade", "O mês vai do dia 1 ao último dia.")
    if periodicidade == "livre" and (ate - de).days + 1 > _DIAS_MAXIMO:
        raise ErroDeDominio("periodo_longo", "O período não pode ter mais de 92 dias.")
    return de, ate


class _Acum:
    def __init__(self) -> None:
        self.vals: dict[str, Decimal] = {}

    def add(self, campo: str, valor: Decimal | None) -> None:
        if valor is None:
            return
        if campo in self.vals:
            self.vals[campo] += valor
        else:
            self.vals[campo] = valor


def _dias_entre(de: date, ate: date) -> list[date]:
    dias = []
    cursor = de
    while cursor <= ate:
        dias.append(cursor)
        cursor += timedelta(days=1)
    return dias


def _medidas_producao(db: Session, de: date, ate: date) -> list[dict]:
    visao = carregar_visao(db)
    fotos: dict = {}
    custos: dict[UUID, Decimal | None] = {}
    medidas = []
    for ordem in _ordens_do_periodo(db, de, ate):
        custo = None
        if ordem.situacao == "concluida":
            _, _, custo, _ = _custo_de_ordem(db, visao, fotos, custos, ordem.produto_id, ordem.unidades)
        concluida = ordem.situacao == "concluida"
        medidas.append(
            {
                "data": ordem.data,
                "produto_id": ordem.produto_id,
                "fornada_id": ordem.fornada_id,
                "planejado": ordem.unidades,
                "produzido": (ordem.unidades_produzidas or 0) if concluida else None,
                "diferenca": ((ordem.unidades_produzidas or 0) - ordem.unidades) if concluida else None,
                "custo": custo,
            }
        )
    return medidas


def _rotulo_grupo(db: Session, agrupar: str, produto: Produto | None, fornada_id: UUID | None) -> tuple[str, str]:
    if agrupar == "nenhum":
        return "total", "Total"
    if agrupar == "produto":
        return (str(produto.id) if produto else "", produto.nome if produto else "")
    if agrupar == "familia":
        if produto is None or produto.familia_id is None:
            return "sem-familia", "Sem família"
        familia = db.get(Familia, produto.familia_id)
        return str(produto.familia_id), (familia.nome if familia else "Sem família")
    fornada = db.get(Fornada, fornada_id) if fornada_id else None
    return (str(fornada_id) if fornada_id else "", fornada.nome if fornada else "")


def _exportar(acum: _Acum | None, campos: list[dict]) -> dict[str, str | None]:
    valores: dict[str, str | None] = {}
    for campo in campos:
        bruto = None if acum is None else acum.vals.get(campo["id"])
        valores[campo["id"]] = _texto(bruto)
    return valores


def _somar_campos(acums: list[_Acum | None], campos: list[dict]) -> dict[str, str | None]:
    saida: dict[str, str | None] = {}
    for campo in campos:
        soma = None
        for acum in acums:
            valor = None if acum is None else acum.vals.get(campo["id"])
            if valor is None:
                continue
            soma = valor if soma is None else soma + valor
        saida[campo["id"]] = _texto(soma)
    return saida


def dados_de(db: Session, org: Organizacao, modelo: dict, *, de: date, ate: date, hoje: date, modelo_id: UUID | None) -> dict:
    """Monta o DadosModelo com as contas do resumo, separadas por dia e pelo agrupamento."""
    ativar_escopo(db, org.id)
    campos = modelo["campos"]
    agrupar = modelo["agrupar"]
    ids = {campo["id"] for campo in campos}
    dias = _dias_entre(de, ate)
    grupos: dict[str, dict] = {}

    def grupo_de(chave: str, nome: str) -> dict:
        return grupos.setdefault(chave, {"nome": nome, "dias": {}})

    if agrupar == "fornada":
        for medida in _medidas_producao(db, de, ate):
            chave, nome = _rotulo_grupo(db, agrupar, None, medida["fornada_id"])
            destino = grupo_de(chave, nome)["dias"].setdefault(medida["data"], _Acum())
            destino.add("planejado", Decimal(medida["planejado"]))
            if medida["produzido"] is not None:
                destino.add("produzido", Decimal(medida["produzido"]))
                destino.add("diferenca", Decimal(medida["diferenca"]))
            destino.add("custo_ingredientes", medida["custo"])
    else:
        por_produto: dict[tuple[UUID, date], _Acum] = {}
        for medida in _medidas_producao(db, de, ate):
            acum = por_produto.setdefault((medida["produto_id"], medida["data"]), _Acum())
            acum.add("planejado", Decimal(medida["planejado"]))
            if medida["produzido"] is not None:
                acum.add("produzido", Decimal(medida["produzido"]))
                acum.add("diferenca", Decimal(medida["diferenca"]))
            acum.add("custo_ingredientes", medida["custo"])
        if not org.fonte_loja and ids & _VENDAS:
            for linha, vendido, valor in _linhas_de_venda(db, de, ate):
                acum = por_produto.setdefault((linha.produto_id, linha.data), _Acum())
                acum.add("vendido_un", vendido)
                acum.add("vendido_valor", valor)
            for acum in por_produto.values():
                produzido = acum.vals.get("produzido")
                vendido = acum.vals.get("vendido_un")
                if produzido is not None and vendido is not None:
                    acum.add("sobra", produzido - vendido)
        for (produto_id, dia), acum in por_produto.items():
            produto = db.get(Produto, produto_id)
            chave, nome = _rotulo_grupo(db, agrupar, produto, None)
            destino = grupo_de(chave, nome)["dias"].setdefault(dia, _Acum())
            for campo in _CAMPOS:
                destino.add(campo, acum.vals.get(campo))
        if "compras" in ids:
            for item in _compras(db, de, ate)["itens"]:
                if item["valor"] is None:
                    continue
                destino = grupo_de("total", "Total")["dias"].setdefault(date.fromisoformat(item["data"]), _Acum())
                destino.add("compras", Decimal(item["valor"]))

    if agrupar == "nenhum":
        grupo_de("total", "Total")
    else:
        vazios = []
        for chave, grupo in grupos.items():
            tem = any(campo["id"] in acum.vals for acum in grupo["dias"].values() for campo in campos)
            if not tem:
                vazios.append(chave)
        for chave in vazios:
            del grupos[chave]

    ordenados = sorted(grupos.items(), key=lambda item: (item[1]["nome"].casefold(), item[0]))
    saida_grupos = []
    totais = []
    for chave, grupo in ordenados:
        acums = [grupo["dias"].get(dia) for dia in dias]
        total = _somar_campos(acums, campos)
        totais.append(total)
        saida_grupos.append(
            {
                "chave": chave,
                "nome": grupo["nome"],
                "linhas": [{"data": dia.isoformat(), "valores": _exportar(grupo["dias"].get(dia), campos)} for dia in dias],
                "total": total,
            }
        )

    marcados = [campo for campo in campos if campo["grafico"]]
    grafico = []
    for dia in dias:
        valores = {}
        for campo in marcados:
            soma = None
            for grupo in grupos.values():
                acum = grupo["dias"].get(dia)
                valor = None if acum is None else acum.vals.get(campo["id"])
                if valor is None:
                    continue
                soma = valor if soma is None else soma + valor
            valores[campo["id"]] = _texto(soma if soma is not None else Decimal(0))
        grafico.append({"data": dia.isoformat(), "valores": valores})

    avisos = [_AVISO_LOJA] if org.fonte_loja and ids & _VENDAS else []
    eco = {
        "titulo": modelo["titulo"],
        "periodicidade": modelo["periodicidade"],
        "campos": modelo["campos"],
        "agrupar": modelo["agrupar"],
        "grafico": modelo["grafico"],
        "papeis": modelo["papeis"],
    }
    if modelo_id is not None:
        eco = {"id": str(modelo_id), **eco}
    return {
        "modelo": eco,
        "de": de.isoformat(),
        "ate": ate.isoformat(),
        "hoje": hoje.isoformat(),
        "dia_aberto": ate == hoje,
        "grupos": saida_grupos,
        "total": _total_geral(totais, campos),
        "grafico": grafico,
        "avisos": avisos,
    }


def _total_geral(totais: list[dict], campos: list[dict]) -> dict[str, str | None]:
    saida = {}
    for campo in campos:
        soma = None
        for item in totais:
            texto = item.get(campo["id"])
            if texto is None:
                continue
            valor = Decimal(texto)
            soma = valor if soma is None else soma + valor
        saida[campo["id"]] = _texto(soma)
    return saida


def _modelo_dict(modelo: RelatorioModelo) -> dict:
    return {
        "titulo": modelo.titulo,
        "periodicidade": modelo.periodicidade,
        "campos": list(modelo.campos),
        "agrupar": modelo.agrupar,
        "grafico": modelo.grafico,
        "papeis": list(modelo.papeis),
    }


def _apresentar(db: Session, modelo: RelatorioModelo, papel: str) -> dict:
    return {
        "id": str(modelo.id),
        **_modelo_dict(modelo),
        "criado_por": _nome_usuario(db, modelo.criado_por) or "",
        "criado_em": modelo.criado_em.isoformat(),
        "atualizado_em": modelo.atualizado_em.isoformat(),
        "editavel": papel == "dono",
    }


def _buscar(db: Session, modelo_id: UUID, papel: str) -> RelatorioModelo:
    modelo = db.get(RelatorioModelo, modelo_id)
    if modelo is None or modelo.apagado_em is not None or papel not in list(modelo.papeis or []):
        raise ErroDeDominio("modelo_inexistente", "Esse relatório não existe.", status=404)
    return modelo


def listar_modelos(db: Session, org: Organizacao, papel: str) -> dict:
    ativar_escopo(db, org.id)
    linhas = db.scalars(
        select(RelatorioModelo)
        .where(RelatorioModelo.apagado_em.is_(None))
        .order_by(RelatorioModelo.titulo)
    )
    visiveis = [modelo for modelo in linhas if papel in list(modelo.papeis or [])]
    return {"modelos": [_apresentar(db, modelo, papel) for modelo in visiveis]}


def obter_modelo(db: Session, org: Organizacao, papel: str, modelo_id: UUID) -> dict:
    ativar_escopo(db, org.id)
    return _apresentar(db, _buscar(db, modelo_id, papel), papel)


def criar_modelo(db: Session, org: Organizacao, papel: str, usuario_id: UUID, corpo: dict) -> dict:
    ativar_escopo(db, org.id)
    dados = validar_modelo(corpo)
    agora = datetime.now(UTC)
    modelo = RelatorioModelo(
        id=uuid4(),
        organizacao_id=org.id,
        criado_por=usuario_id,
        criado_em=agora,
        atualizado_em=agora,
        **dados,
    )
    db.add(modelo)
    db.flush()
    return _apresentar(db, modelo, papel)


def editar_modelo(db: Session, org: Organizacao, papel: str, modelo_id: UUID, corpo: dict) -> dict:
    ativar_escopo(db, org.id)
    modelo = _buscar(db, modelo_id, papel)
    dados = validar_modelo(corpo)
    for chave, valor in dados.items():
        setattr(modelo, chave, valor)
    modelo.atualizado_em = datetime.now(UTC)
    db.flush()
    return _apresentar(db, modelo, papel)


def apagar_modelo(db: Session, org: Organizacao, papel: str, modelo_id: UUID) -> None:
    ativar_escopo(db, org.id)
    modelo = _buscar(db, modelo_id, papel)
    modelo.apagado_em = datetime.now(UTC)
    modelo.atualizado_em = modelo.apagado_em
    db.flush()


def previa_modelo(db: Session, org: Organizacao, corpo: dict, hoje: date) -> dict:
    dados = validar_modelo(corpo)
    de, ate = periodo_padrao(dados["periodicidade"], hoje)
    return dados_de(db, org, dados, de=de, ate=ate, hoje=hoje, modelo_id=None)


def dados_modelo(
    db: Session,
    org: Organizacao,
    papel: str,
    modelo_id: UUID,
    de: date | None,
    ate: date | None,
    hoje: date,
) -> dict:
    ativar_escopo(db, org.id)
    modelo = _buscar(db, modelo_id, papel)
    inicio, fim = periodo_do_modelo(modelo.periodicidade, de, ate, hoje)
    return dados_de(db, org, _modelo_dict(modelo), de=inicio, ate=fim, hoje=hoje, modelo_id=modelo.id)
