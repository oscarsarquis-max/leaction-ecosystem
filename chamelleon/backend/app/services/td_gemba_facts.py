"""Ocorrências reais do gemba para a Gênese. O perfil decide a fonte."""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from datetime import date, timedelta
from typing import Any

from app.database.models import db
from app.models.inove_sync_models import GembaLesson
from app.models.kaizen_models import (
    EVENT_TYPE_AULA_INTERROMPIDA,
    GembaEvent,
    GembaPoint,
)
from app.services.field_operations_profile_service import gemba_for_tenant
from app.services.operational_service import OperationalService
from app.services.school_week_service import _cause_of_lesson, _is_interrupted, _is_substitution

logger = logging.getLogger(__name__)

EMPTY_GEMBA_NOTE = "Sem ocorrências do gemba nos últimos 30 dias"
PERIOD_DAYS = 30


def collect_gemba_facts(tenant_id: uuid.UUID) -> dict[str, Any]:
    """Mesmo formato para turma e canteiro. Sem ocorrência, a lista fica vazia."""
    profile = gemba_for_tenant(tenant_id) or {}
    view = profile.get("planning_view")
    if view == "semana_escola":
        return _turma_facts(tenant_id, profile)
    if view == "canteiro_semanal":
        return _canteiro_facts(profile)
    return _empty(profile=None)


def choose_gemba_block(
    candidates: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str]:
    """Prefere o bloco do domínio de processos ou de rotina. O primeiro candidato é o último recurso."""
    if not candidates:
        return None, "Não havia bloco do framework para acoplar a sprint de gemba."

    def rank(candidate: dict[str, Any]) -> tuple[int, float]:
        blob = " ".join(
            str(candidate.get(key) or "")
            for key in ("domain_name", "domain_key", "name_bloc", "dimension_name")
        ).lower()
        if any(token in blob for token in ("rotina", "processo", "pedag")):
            return (0, -(candidate.get("gap_fp") or 0))
        if candidate.get("paneldx_domain") == "Processos":
            return (1, -(candidate.get("gap_fp") or 0))
        return (2, -(candidate.get("gap_fp") or 0))

    chosen = sorted(candidates, key=rank)[0]
    reason = (
        f"Bloco «{chosen.get('name_bloc')}» da dimensão {chosen.get('dimension_name')} "
        f"e do domínio {chosen.get('domain_name')}: é o par mais próximo de processos e rotina."
    )
    return chosen, reason


def _empty(*, profile: str | None) -> dict[str, Any]:
    return {
        "profile": profile,
        "period_days": PERIOD_DAYS,
        "has_occurrences": False,
        "occurrences": [],
        "total": 0,
        "summary": EMPTY_GEMBA_NOTE,
        "primary_cause": None,
        "primary_count": 0,
        "unit_label": None,
        "title": None,
    }


def _turma_facts(tenant_id: uuid.UUID, profile: dict[str, Any]) -> dict[str, Any]:
    end = date.today()
    start = end - timedelta(days=PERIOD_DAYS)
    lessons = (
        GembaLesson.query.filter(
            GembaLesson.tenant_id == tenant_id,
            GembaLesson.lesson_date >= start,
            GembaLesson.lesson_date <= end,
        )
        .all()
    )
    interrupted = [row for row in lessons if _is_interrupted(row)]
    substitutions = [row for row in lessons if _is_substitution(row)]
    signaled = [row for row in lessons if _cause_of_lesson(row)]
    events = (
        GembaEvent.query.filter(
            GembaEvent.tenant_id == tenant_id,
            GembaEvent.event_type == EVENT_TYPE_AULA_INTERROMPIDA,
            GembaEvent.event_date >= start,
            GembaEvent.event_date <= end,
        )
        .count()
    )
    causes: Counter[str] = Counter()
    for row in signaled:
        cause = _cause_of_lesson(row)
        if cause:
            causes[cause] += 1
    if events and not causes:
        causes["Aula interrompida"] = events
    primary_cause, primary_count = causes.most_common(1)[0] if causes else (None, 0)
    other = max(0, len(signaled) - len(interrupted) - len(substitutions))
    total = len(signaled) + (events if not interrupted else 0)
    if total <= 0:
        return _empty(profile="turma")

    pieces = []
    if interrupted:
        pieces.append(f"{len(interrupted)} aulas interrompidas")
    if substitutions:
        pieces.append(f"{len(substitutions)} substituições")
    if other:
        pieces.append(f"{other} outras ocorrências de aula")
    event_label = "1 evento de aula interrompida" if events == 1 else f"{events} eventos de aula interrompida"
    if events and not interrupted:
        pieces.append(event_label)
    elif events:
        pieces.append(f"{event_label} no mesmo período")
    summary = " e ".join(pieces) + f" nos últimos {PERIOD_DAYS} dias"
    if primary_cause:
        summary += f"; causa mais frequente: {primary_cause} ({primary_count})"
    unit = _most_common_point_name([*interrupted, *substitutions])
    title_cause = primary_cause or "ocorrências das aulas"
    return {
        "profile": "turma",
        "planning_view": profile.get("planning_view"),
        "period_days": PERIOD_DAYS,
        "has_occurrences": True,
        "occurrences": [
            {"type": "aula_interrompida", "quantity": len(interrupted), "period_days": PERIOD_DAYS, "unit": unit},
            {"type": "substituicao", "quantity": len(substitutions), "period_days": PERIOD_DAYS, "unit": unit},
            {"type": "evento_aula_interrompida", "quantity": events, "period_days": PERIOD_DAYS, "unit": unit},
        ],
        "total": total,
        "summary": summary,
        "primary_cause": primary_cause,
        "primary_count": primary_count,
        "unit_label": unit,
        "title": f"Reduzir aulas interrompidas — {title_cause}",
    }


def _canteiro_facts(profile: dict[str, Any]) -> dict[str, Any]:
    end = date.today()
    start = end - timedelta(days=PERIOD_DAYS)
    try:
        summary = OperationalService().reports_summary(start_date=start, end_date=end, site_id=None)
        impediments = list(summary.get("consolidated_impediments") or [])
    except Exception as exc:
        logger.warning("Não foi possível agregar impeditivos do canteiro: %s", exc)
        impediments = []
    if not impediments:
        facts = _empty(profile="canteiro")
        facts["planning_view"] = profile.get("planning_view")
        return facts
    causes: Counter[str] = Counter()
    units: Counter[str] = Counter()
    for row in impediments:
        detail = str(row.get("impediment_details") or "").strip() or "Impeditivo sem detalhe"
        causes[detail] += 1
        site = str(row.get("site_name") or "").strip()
        if site:
            units[site] += 1
    primary_cause, primary_count = causes.most_common(1)[0]
    unit = units.most_common(1)[0][0] if units else None
    text = (
        f"{len(impediments)} metas não cumpridas no canteiro nos últimos {PERIOD_DAYS} dias; "
        f"causa mais frequente: {primary_cause} ({primary_count})"
    )
    return {
        "profile": "canteiro",
        "planning_view": profile.get("planning_view"),
        "period_days": PERIOD_DAYS,
        "has_occurrences": True,
        "occurrences": [
            {
                "type": "meta_nao_cumprida",
                "quantity": len(impediments),
                "period_days": PERIOD_DAYS,
                "unit": unit,
                "cause": primary_cause,
            }
        ],
        "total": len(impediments),
        "summary": text,
        "primary_cause": primary_cause,
        "primary_count": primary_count,
        "unit_label": unit,
        "title": f"Reduzir impeditivos do canteiro — {primary_cause}",
        "impediments": impediments,
    }


def _most_common_point_name(lessons: list[GembaLesson]) -> str | None:
    if not lessons:
        return None
    counts: Counter[str] = Counter()
    for row in lessons:
        point = db.session.get(GembaPoint, row.gemba_point_id) if row.gemba_point_id else None
        if point and point.name:
            counts[point.name] += 1
    if not counts:
        return None
    return counts.most_common(1)[0][0]
