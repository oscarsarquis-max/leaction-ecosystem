"""Validade da assinatura mensal do School.

O Hub grava o mês no pedido e não avisa o fim. A escola controla o vencimento.
NULL em plano_valido_ate não vence (contratos avulsos, inclusive os atuais).
"""
from __future__ import annotations

import calendar
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")
TOLERANCIA_DIAS = 3

SKUS_MENSAIS = frozenset(
    {
        "school-individual-30",
        "school-individual-100",
        "school-rede-200",
    }
)


def hoje_sp() -> date:
    return datetime.now(FUSO).date()


def somar_meses(base: date, meses: int) -> date:
    month_index = base.month - 1 + int(meses)
    year = base.year + month_index // 12
    month = month_index % 12 + 1
    day = min(base.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def data_iso(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    return text[:10] or None


def period_months_do_evento(payload: dict, sku: str | None) -> int:
    if str(sku or "").strip() not in SKUS_MENSAIS:
        return 0
    for key in ("period_months", "meses"):
        if key in payload and payload[key] is not None:
            try:
                n = int(payload[key])
            except (TypeError, ValueError):
                continue
            if n > 0:
                return n
    return 1


def proxima_validade(atual: date | None, meses: int, hoje: date | None = None) -> date:
    """max(hoje, vencimento atual) + meses. Sem data anterior, conta a partir de hoje."""
    base_hoje = hoje or hoje_sp()
    if atual is None or atual < base_hoje:
        base = base_hoje
    else:
        base = atual
    return somar_meses(base, meses)


def aplicar_pagamento_no_plano(cur: Any, instituicao_id: str, sku: str | None, payload: dict) -> date | None:
    """Marca a escola como paga. No SKU mensal, estende plano_valido_ate."""
    meses = period_months_do_evento(payload, sku)
    if meses <= 0:
        cur.execute(
            """
            UPDATE public.school_instituicoes
               SET plano = 'pago',
                   updated_at = CURRENT_TIMESTAMP
             WHERE id = %s
            """,
            (instituicao_id,),
        )
        return None
    cur.execute(
        """
        SELECT plano_valido_ate
          FROM public.school_instituicoes
         WHERE id = %s
        """,
        (instituicao_id,),
    )
    row = cur.fetchone() or {}
    atual = row.get("plano_valido_ate")
    if isinstance(atual, datetime):
        atual = atual.date()
    novo = proxima_validade(atual, meses)
    cur.execute(
        """
        UPDATE public.school_instituicoes
           SET plano = 'pago',
               plano_valido_ate = %s,
               updated_at = CURRENT_TIMESTAMP
         WHERE id = %s
        """,
        (novo, instituicao_id),
    )
    return novo


def vencer_planos(cur: Any, instituicao_id: str | None = None, hoje: date | None = None) -> int:
    """Passou a tolerância de 3 dias: volta a gratuito. Não apaga licenças nem professores."""
    dia = hoje or hoje_sp()
    if instituicao_id:
        cur.execute(
            """
            UPDATE public.school_instituicoes
               SET plano = 'gratuito',
                   updated_at = CURRENT_TIMESTAMP
             WHERE id = %s
               AND plano <> 'gratuito'
               AND plano_valido_ate IS NOT NULL
               AND %s::date > plano_valido_ate + %s
            """,
            (instituicao_id, dia, TOLERANCIA_DIAS),
        )
    else:
        cur.execute(
            """
            UPDATE public.school_instituicoes
               SET plano = 'gratuito',
                   updated_at = CURRENT_TIMESTAMP
             WHERE plano <> 'gratuito'
               AND plano_valido_ate IS NOT NULL
               AND %s::date > plano_valido_ate + %s
            """,
            (dia, TOLERANCIA_DIAS),
        )
    return int(cur.rowcount or 0)
