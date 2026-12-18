"""Blocos do Cockpit da escola: presente, urgência e a meta da próxima rodada.

As perguntas de futuro medem urgência (0–5). Não são ambição e não são a meta.
O recorte setorial gravado na submissão não entra na tela: não é a referência de outras escolas.
"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.professional_role_catalog import (
    BASE_ROLE_LABELS,
    EDUCATION_PROJECT_LABELS,
    IT_ROLE_VALUES,
)
from app.core.sector_constants import LEGACY_DIME_ID_TO_KEY
from app.database.models import (
    AssessmentItem,
    AssessmentResponse,
    AssessmentSubmission,
    FrameworkBlock,
    FrameworkDeliverable,
    FrameworkDimension,
    FrameworkDomain,
    MaturityLevel,
    db,
)
from app.models.capacity_models import Professional, SprintSquad, SQUAD_MAX_EXECUTION_ALLOCATIONS
from app.models.kaizen_models import (
    GembaPoint,
    KaizenTicket,
    Restriction,
    STAGE_ALERTA,
    STAGE_CINCO_PORQUES,
    STAGE_CONCLUIDO,
    STAGE_CONTENCAO,
    STAGE_PADRONIZACAO,
)
from app.models.okr_models import OkrDriver, OkrKeyResult, OkrObjective
from app.models.td_models import TdAtividade, TdKanbanStage, TdSprint
from app.services.okr_framework_matrix import (
    DIMENSION_ORDER,
    DOMAIN_ORDER,
    dimension_display_name,
    sector_dimension_key,
    tenant_uses_education_matrix,
)

_PAREN_SUFFIX = re.compile(r"\s*\([^)]*\)\s*$")
_KEY_TO_LEGACY = {key: legacy for legacy, key in LEGACY_DIME_ID_TO_KEY.items()}
_LEVEL_BANDS = {1: "0 a 1,5", 2: "1,5 a 2,5", 3: "2,5 a 3,5", 4: "3,5 a 5"}
_OPEN_SQUAD_STAGES = {
    TdKanbanStage.BACKLOG.value,
    TdKanbanStage.KAIZEN_ENTRADA.value,
    TdKanbanStage.PLANEJADA.value,
    TdKanbanStage.EXECUCAO.value,
}
_FUNNEL = (
    (STAGE_ALERTA, "Alertas"),
    (STAGE_CONTENCAO, "Contenção"),
    (STAGE_CINCO_PORQUES, "5 Porquês"),
    (STAGE_PADRONIZACAO, "Padronização"),
)


def cell_priority(present: float | None, urgency: float | None) -> float | None:
    if present is None or urgency is None:
        return None
    return round(max(0.0, 4.0 - float(present)) * float(urgency) / 2.0, 2)


def _challenge_origin(origin_type: str | None) -> str:
    value = str(origin_type or "").strip().lower()
    if value == "kaizen_emergent":
        return "Gemba"
    if value == "dexter":
        return "DeXter"
    return "Roadmap"


def allocation_status(active_squads: int, limit: int = SQUAD_MAX_EXECUTION_ALLOCATIONS) -> str:
    if active_squads >= limit:
        return "Sobrecarregada"
    if active_squads >= 1:
        return "Alocada"
    return "Livre"


def display_role(role: str | None, *, education: bool) -> str:
    value = (role or "").strip()
    if education:
        return EDUCATION_PROJECT_LABELS.get(value, value or "Outro")
    return BASE_ROLE_LABELS.get(value, value or "Outro")


def is_legacy_it_role(role: str | None) -> bool:
    return (role or "").strip() in IT_ROLE_VALUES


def strip_parenthetical(name: str | None, fallback: str = "") -> str:
    raw = (name or "").strip()
    if not raw:
        return fallback
    return _PAREN_SUFFIX.sub("", raw).strip() or fallback


def mark_framework_changes(history: list[dict[str, Any]]) -> None:
    previous = None
    for point in history:
        current = point.get("framework_id")
        point["framework_changed"] = previous is not None and current != previous
        previous = current


def next_round_target(tenant_id: uuid.UUID) -> float | None:
    rows = (
        OkrKeyResult.query.filter(
            OkrKeyResult.tenant_id == tenant_id,
            OkrKeyResult.kr_type == "maturidade",
            OkrKeyResult.target_value.isnot(None),
        ).all()
    )
    if not rows:
        return None
    return round(sum(float(row.target_value) for row in rows) / len(rows), 2)


def dimension_targets(tenant_id: uuid.UUID) -> dict[str, float]:
    """Meta do resultado-chave de maturidade de cada dimensão. Sem KR, a dimensão fica de fora."""
    rows = (
        db.session.query(OkrDriver.dimension_key, OkrKeyResult.target_value)
        .join(OkrObjective, OkrObjective.driver_id == OkrDriver.id)
        .join(OkrKeyResult, OkrKeyResult.objective_id == OkrObjective.id)
        .filter(
            OkrKeyResult.tenant_id == tenant_id,
            OkrKeyResult.kr_type == "maturidade",
            OkrKeyResult.target_value.isnot(None),
            OkrDriver.dimension_key.isnot(None),
        )
        .all()
    )
    grouped: dict[str, list[float]] = defaultdict(list)
    for key, target in rows:
        grouped[str(key)].append(float(target))
    return {key: round(sum(values) / len(values), 2) for key, values in grouped.items()}


def strategic_briefing(gaps: list[dict[str, Any]], dimensions: list[dict[str, Any]]) -> dict[str, Any]:
    ranked = [gap for gap in gaps if gap.get("priority") is not None]
    if ranked:
        gap = max(ranked, key=lambda item: float(item["priority"]))
        return _card(
            "estrategico",
            "Agente Estratégico",
            "AE",
            f"{gap.get('name') or 'Esta célula'} é a lacuna de maior prioridade e ainda não tem resultado-chave.",
            "Lacuna descoberta",
            "Abrir a célula",
            gap.get("href") or "/strategic-planning",
        )
    scored = [item for item in dimensions if item.get("present") is not None]
    if scored:
        worst = min(scored, key=lambda item: float(item["present"]))
        return _card(
            "estrategico",
            "Agente Estratégico",
            "AE",
            f"{worst['name']} é a dimensão com o menor presente.",
            "Menor presente",
            "Ver a dimensão",
            "/#jornada",
        )
    return _quiet("estrategico", "Agente Estratégico", "AE")


def tactical_briefing(
    unstaffed: list[dict[str, Any]],
    stalled: list[dict[str, Any]],
    at_risk: list[dict[str, Any]],
) -> dict[str, Any]:
    if at_risk:
        kr = min(at_risk, key=lambda item: float(item.get("progress") if item.get("progress") is not None else 0))
        code = kr.get("code") or "sem código"
        return _card(
            "tatico",
            "Agente Tático",
            "AT",
            f"O resultado-chave {code} está em risco.",
            "KR em risco",
            "Ver o resultado",
            "/strategic-planning",
        )
    if stalled:
        sprint = max(stalled, key=lambda item: int(item.get("days") or 0))
        return _card(
            "tatico",
            "Agente Tático",
            "AT",
            f"A sprint «{sprint['title']}» está parada.",
            "Sprint parada",
            "Abrir a sprint",
            f"/td/kanban?sprint={sprint['id']}",
        )
    if unstaffed:
        sprint = unstaffed[0]
        return _card(
            "tatico",
            "Agente Tático",
            "AT",
            f"A sprint «{sprint['title']}» está planejada e ainda não tem equipe.",
            "Sprint sem equipe",
            "Abrir a sprint",
            f"/td/kanban?sprint={sprint['id']}",
        )
    return _quiet("tatico", "Agente Tático", "AT")


def dexter_briefing(hotspot: dict[str, Any] | None, ticket: dict[str, Any] | None) -> dict[str, Any]:
    if hotspot and int(hotspot.get("count") or 0) > 0:
        return _card(
            "dexter",
            "DeXter",
            "DX",
            f"{hotspot['name']} é a turma com mais ocorrências nesta semana ({hotspot['count']}).",
            "Do Gemba",
            "Ver a semana",
            "/operational/reports",
        )
    if ticket:
        return _card(
            "dexter",
            "DeXter",
            "DX",
            f"O ticket «{ticket['title']}» espera uma decisão.",
            "Do Gemba",
            "Decidir",
            f"/kaizen?ticket={ticket['id']}",
        )
    return _quiet("dexter", "DeXter", "DX")


def build_school_blocks(
    tenant_id: uuid.UUID,
    *,
    today=None,
    latest: AssessmentSubmission | None = None,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    moment = today or datetime.now(timezone.utc)
    if isinstance(moment, datetime):
        day = moment.date()
        clock = moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    else:
        day = moment
        clock = datetime.now(timezone.utc)
    education = tenant_uses_education_matrix(tenant_id)
    if history is not None:
        mark_framework_changes(history)
    dimensions = _dimensions(tenant_id, latest)
    board = _dashboard(tenant_id)
    matrix = _matrix(tenant_id, latest, dimensions, board)
    return {
        "education": education,
        "levels": _levels(tenant_id, latest),
        "dimensions": dimensions,
        "matrix": matrix,
        "dexter_today": dexter_today(tenant_id, dimensions, board, clock),
        "kpis": _kpis(tenant_id, history or [], day, board),
        "team": _team(tenant_id, education),
        "next_round_target": next_round_target(tenant_id),
        "gemba_extra": _gemba_extra(tenant_id, clock),
        "challenge_extra": _challenge_extra(tenant_id, board),
    }


def cell_detail(tenant_id: uuid.UUID, dimension_key: str, domain_key: str) -> dict[str, Any]:
    dimension = (dimension_key or "").strip()
    domain = (domain_key or "").strip().lower()
    latest = _latest_submission(tenant_id)
    dimensions = _dimensions(tenant_id, latest)
    current = next((item for item in dimensions if item["key"] == dimension), None)
    scores = _cell_score_map(latest)
    cell = scores.get((dimension, domain), {})
    questions = _cell_questions(tenant_id, latest, dimension, domain)
    blocks = _cell_blocks(tenant_id, dimension, domain)
    krs = [
        {"id": item["id"], "code": item["code"], "description": item["description"]}
        for item in _kr_rows(tenant_id)
        if item["dimension_key"] == dimension and item["domain_key"] == domain
    ]
    payload = {
        "dimension_key": dimension,
        "domain_key": domain,
        "dimension_name": (current or {}).get("name") or dimension,
        "domain_name": _domain_label(tenant_id, domain),
        "present": cell.get("pres"),
        "dimension_target": (current or {}).get("target"),
        "urgency": cell.get("urgency"),
        "urgency_label": cell.get("urgency_label"),
        "priority": cell_priority(cell.get("pres"), cell.get("urgency")),
        "present_questions": questions["present"],
        "future_questions": questions["future"],
        "blocks": blocks,
        "key_results": krs,
        "challenges": _linked_challenges(tenant_id, {item["id"] for item in krs}),
    }
    return _attach_cell_sector(tenant_id, payload)


def _attach_cell_sector(tenant_id: uuid.UUID, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        from app.services.sector_benchmark import company_reference_map

        mapping = company_reference_map(tenant_id)
        payload["sector"] = mapping.get(f"{payload['dimension_key']}|{payload['domain_key']}")
    except Exception:
        payload["sector"] = None
    return payload


def _card(layer, name, sigil, text, tag, action, href) -> dict[str, Any]:
    return {
        "layer": layer,
        "name": name,
        "sigil": sigil,
        "text": text,
        "tag": tag,
        "action_label": action,
        "href": href,
        "signal": True,
    }


def _quiet(layer, name, sigil) -> dict[str, Any]:
    return {
        "layer": layer,
        "name": name,
        "sigil": sigil,
        "text": "Nada urgente agora.",
        "tag": None,
        "action_label": None,
        "href": None,
        "signal": False,
    }


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def _dashboard(tenant_id: uuid.UUID) -> dict[str, Any]:
    from app.services.okr_dashboard import build_okr_dashboard

    return build_okr_dashboard(tenant_id)


def _latest_submission(tenant_id: uuid.UUID) -> AssessmentSubmission | None:
    return (
        AssessmentSubmission.query.filter(
            AssessmentSubmission.tenant_id == tenant_id,
            AssessmentSubmission.status == "completed",
        )
        .order_by(AssessmentSubmission.created_at.desc())
        .first()
    )


def _levels(tenant_id: uuid.UUID, latest: AssessmentSubmission | None) -> dict[str, Any]:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    rows = []
    if framework is not None:
        rows = (
            MaturityLevel.query.filter_by(framework_id=framework.id)
            .order_by(MaturityLevel.level.asc())
            .all()
        )
    current_name = latest.maturity_level_name if latest else None
    return {
        "current_name": current_name,
        "current_score": _num(latest.score_global) if latest else None,
        "items": [
            {
                "level": row.level,
                "name": row.name,
                "band": _LEVEL_BANDS.get(int(row.level or 0)),
                "description": row.description,
                "current": bool(current_name and row.name == current_name),
            }
            for row in rows
        ],
    }


def _dimensions(tenant_id: uuid.UUID, latest: AssessmentSubmission | None) -> list[dict[str, Any]]:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    if framework is None:
        return []
    rows = FrameworkDimension.query.filter_by(framework_id=framework.id).all()
    present_map = (latest.pdim_pres or {}) if latest else {}
    targets = dimension_targets(tenant_id)
    sector_key = sector_dimension_key(tenant_id)
    ordered = sorted(
        rows,
        key=lambda row: (
            DIMENSION_ORDER.index(row.dimension_key) if row.dimension_key in DIMENSION_ORDER else 99,
            row.legacy_id_dime or 0,
        ),
    )
    items = []
    for row in ordered:
        legacy = _KEY_TO_LEGACY.get(row.dimension_key or "")
        chave = str(legacy) if legacy is not None else None
        present = _num(present_map.get(chave)) if chave else None
        target = targets.get(row.dimension_key or "")
        distance = None if present is None or target is None else round(present - target, 2)
        items.append(
            {
                "key": row.dimension_key,
                "name": dimension_display_name(row.name_dime, row.dimension_key or ""),
                "perspective": row.perspective_dime,
                "present": present,
                "target": target,
                "distance": distance,
                "is_sector_dimension": bool(sector_key and row.dimension_key == sector_key),
            }
        )
    return items


def _cell_score_map(latest: AssessmentSubmission | None) -> dict[tuple[str, str], dict[str, Any]]:
    if latest is None:
        return {}
    from app.services.okr_maturity import cell_scores_for_submission

    cells = cell_scores_for_submission(latest)
    return {(cell["dimension_key"], cell["domain_key"]): cell for cell in cells}


def _kr_rows(tenant_id: uuid.UUID) -> list[dict[str, Any]]:
    drivers = (
        OkrDriver.query.filter_by(tenant_id=tenant_id)
        .order_by(OkrDriver.sort_order.asc(), OkrDriver.name.asc())
        .all()
    )
    catalog = []
    for driver in drivers:
        for objective in driver.objectives:
            for index, row in enumerate(objective.key_results, start=1):
                catalog.append(
                    {
                        "id": str(row.id),
                        "code": f"{driver.dimension_key}-{index}" if driver.dimension_key else f"KR-{index}",
                        "description": row.description,
                        "dimension_key": driver.dimension_key,
                        "domain_key": (row.domain_key or "").lower() or None,
                    }
                )
    return catalog


def _matrix(tenant_id, latest, dimensions, board) -> dict[str, Any]:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    if framework is None:
        return {"dimensions": [], "domains": [], "cells": []}
    domains = FrameworkDomain.query.filter_by(framework_id=framework.id).all()
    domains = sorted(
        domains,
        key=lambda row: (
            DOMAIN_ORDER.index(row.domain_key) if row.domain_key in DOMAIN_ORDER else 99,
            row.legacy_id_doma or 0,
        ),
    )
    scores = _cell_score_map(latest)
    linked = defaultdict(list)
    for item in _kr_rows(tenant_id):
        if item["dimension_key"] and item["domain_key"]:
            linked[(item["dimension_key"], item["domain_key"])].append(item)
    counts = _challenge_counts(board)
    cells = []
    for dimension in dimensions:
        for domain in domains:
            score = scores.get((dimension["key"], domain.domain_key), {})
            present = score.get("pres")
            urgency = score.get("urgency")
            krs = linked.get((dimension["key"], domain.domain_key), [])
            cells.append(
                {
                    "dimension_key": dimension["key"],
                    "domain_key": domain.domain_key,
                    "pres": present,
                    "urgency": urgency,
                    "urgency_label": score.get("urgency_label"),
                    "priority": cell_priority(present, urgency),
                    "kr_codes": [item["code"] for item in krs],
                    "challenge_count": sum(counts.get(item["id"], 0) for item in krs),
                }
            )
    return {
        "dimensions": [{"key": item["key"], "name": item["name"]} for item in dimensions],
        "domains": [
            {
                "key": row.domain_key,
                "name": strip_parenthetical(row.name_doma, row.domain_key or ""),
            }
            for row in domains
        ],
        "cells": cells,
    }


def _challenge_counts(board: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for driver in board.get("drivers") or []:
        for objective in driver.get("objectives") or []:
            for kr in objective.get("key_results") or []:
                counts[str(kr.get("id"))] = len(kr.get("challenges") or [])
    return counts


def _attention(tenant_id, dimensions, board, moment):
    """Sinais do dia, na mesma ordem do briefing antigo, sem nome de agente."""
    del dimensions
    coverage = board.get("coverage") or {}
    dim_names = {item["key"]: item["name"] for item in coverage.get("dimensions") or []}
    dom_names = {
        item["key"]: strip_parenthetical(item.get("name"), item["key"])
        for item in coverage.get("domains") or []
    }
    gaps = []
    for lacuna in coverage.get("lacunas") or []:
        gaps.append(
            {
                "priority": lacuna.get("priority"),
                "name": f"{dim_names.get(lacuna['dimension_key'], lacuna['dimension_key'])} · {dom_names.get(lacuna['domain_key'], lacuna['domain_key'])}",
                "href": (
                    f"/strategic-planning?dimension={lacuna['dimension_key']}&domain={lacuna['domain_key']}"
                ),
            }
        )
    unstaffed, stalled = _sprint_signals(tenant_id, moment)
    at_risk = []
    for driver in board.get("drivers") or []:
        for objective in driver.get("objectives") or []:
            for kr in objective.get("key_results") or []:
                if kr.get("kr_type") == "maturidade" or kr.get("status") != "Em risco":
                    continue
                at_risk.append(
                    {
                        "code": kr.get("code"),
                        "progress": kr.get("pace_pct") if kr.get("pace_pct") is not None else kr.get("progress_pct"),
                    }
                )
    hotspot, ticket = _gemba_signals(tenant_id, moment)
    return hotspot, ticket, unstaffed, stalled, at_risk, gaps


def collect_dexter_today(hotspot, ticket, unstaffed, stalled, at_risk, gaps) -> list[dict[str, Any]]:
    """Até 3 itens, por regra fixa: Gemba, Kaizen, sprint, KR em risco, lacuna."""
    items: list[dict[str, Any]] = []
    if hotspot and int(hotspot.get("count") or 0) > 0:
        items.append(
            {
                "kind": "gemba",
                "text": (
                    f"{hotspot.get('name') or 'Uma turma'} é a turma com mais ocorrências "
                    f"nesta semana ({int(hotspot.get('count') or 0)})."
                ),
                "action_label": "Transformar em desafio",
                "href": "/td/kanban",
            }
        )
    if ticket:
        items.append(
            {
                "kind": "kaizen",
                "text": f"«{ticket.get('title') or 'Um ticket'}» espera a sua decisão no Kaizen.",
                "action_label": "Decidir agora",
                "href": f"/kaizen?ticket={ticket.get('id')}",
            }
        )
    sprint = None
    sprint_text = None
    if stalled:
        sprint = max(stalled, key=lambda item: int(item.get("days") or 0))
        sprint_text = f"O desafio «{sprint.get('title') or 'Sem título'}» está parado."
    elif unstaffed:
        sprint = unstaffed[0]
        sprint_text = (
            f"O desafio «{sprint.get('title') or 'Sem título'}» está planejado e ainda não tem equipe."
        )
    if sprint is not None:
        items.append(
            {
                "kind": "sprint",
                "text": sprint_text,
                "action_label": "Formar squad",
                "href": f"/td/kanban?sprint={sprint.get('id')}",
            }
        )
    if at_risk:
        kr = min(
            at_risk,
            key=lambda item: float(item.get("progress") if item.get("progress") is not None else 0),
        )
        code = kr.get("code") or "sem código"
        items.append(
            {
                "kind": "kr",
                "text": f"O resultado-chave {code} está em risco.",
                "action_label": "Ver KR",
                "href": "/strategic-planning",
            }
        )
    ranked = [gap for gap in gaps if gap.get("priority") is not None]
    if ranked:
        gap = max(ranked, key=lambda item: float(item["priority"]))
        items.append(
            {
                "kind": "lacuna",
                "text": (
                    f"{gap.get('name') or 'Esta célula'} é a lacuna de maior prioridade "
                    "e ainda não tem resultado-chave."
                ),
                "action_label": "Criar KR",
                "href": gap.get("href") or "/strategic-planning",
            }
        )
    return items[:3]


def dexter_today(tenant_id, dimensions, board, moment) -> list[dict[str, Any]]:
    return collect_dexter_today(*_attention(tenant_id, dimensions, board, moment))


def dexter_today_for_tenant(tenant_id: uuid.UUID, moment=None) -> list[dict[str, Any]]:
    clock = moment or datetime.now(timezone.utc)
    if isinstance(clock, datetime) and clock.tzinfo is None:
        clock = clock.replace(tzinfo=timezone.utc)
    latest = _latest_submission(tenant_id)
    dimensions = _dimensions(tenant_id, latest)
    board = _dashboard(tenant_id)
    return dexter_today(tenant_id, dimensions, board, clock)


def _sprint_signals(tenant_id, moment):
    sprints = TdSprint.query.filter(
        TdSprint.tenant_id == tenant_id,
        TdSprint.kanban_stage.in_([TdKanbanStage.PLANEJADA.value, TdKanbanStage.EXECUCAO.value]),
    ).all()
    squad_ids = set()
    if sprints:
        squad_ids = {
            row.sprint_id
            for row in SprintSquad.query.filter(SprintSquad.sprint_id.in_([sprint.id for sprint in sprints])).all()
        }
    unstaffed = []
    stalled = []
    for sprint in sprints:
        if sprint.kanban_stage == TdKanbanStage.PLANEJADA.value and sprint.id not in squad_ids:
            unstaffed.append({"id": str(sprint.id), "title": sprint.title})
        if sprint.kanban_stage == TdKanbanStage.EXECUCAO.value:
            updated = sprint.updated_at
            if updated is not None and updated.tzinfo is None:
                updated = updated.replace(tzinfo=timezone.utc)
            days = (moment - updated).days if updated is not None else 0
            if days > 14:
                stalled.append({"id": str(sprint.id), "title": sprint.title, "days": days})
    return unstaffed, stalled


def _gemba_signals(tenant_id, moment):
    week_start = (moment - timedelta(days=moment.weekday())).date()
    row = (
        db.session.query(GembaPoint.name, db.func.count(Restriction.id))
        .join(Restriction, Restriction.gemba_point_id == GembaPoint.id)
        .filter(Restriction.tenant_id == tenant_id, Restriction.occurrence_date >= week_start)
        .group_by(GembaPoint.name)
        .order_by(db.func.count(Restriction.id).desc())
        .first()
    )
    hotspot = {"name": row[0], "count": int(row[1])} if row and row[1] else None
    ticket = (
        KaizenTicket.query.filter(
            KaizenTicket.tenant_id == tenant_id,
            KaizenTicket.workflow_stage == STAGE_CINCO_PORQUES,
        )
        .order_by(KaizenTicket.updated_at.asc())
        .first()
    )
    waiting = None
    if ticket is not None:
        analysis = ticket.root_cause_analysis or {}
        if analysis.get("within_local_control") is None and (analysis.get("root_cause") or analysis.get("why_5")):
            waiting = {"id": str(ticket.id), "title": ticket.title}
    return hotspot, waiting


def _kpis(tenant_id, history, day, board) -> list[dict[str, Any]]:
    from app.services.cockpit_service import _ppc_weekly

    maturity = [
        {"label": point.get("created_at"), "value": point.get("score_global")}
        for point in history
        if point.get("score_global") is not None
    ]
    ppc = _ppc_weekly(tenant_id, day)
    aulas = [{"label": item.get("week"), "value": item.get("pct")} for item in ppc]
    summary = board.get("summary") or {}
    measured = int(summary.get("measured") or 0)
    on_pace = int(summary.get("on_pace") or 0)
    ritmo = []
    if measured:
        ritmo = [{"label": "agora", "value": round(on_pace / measured * 100.0, 1)}]
    execution_count = TdSprint.query.filter(
        TdSprint.tenant_id == tenant_id,
        TdSprint.kanban_stage == TdKanbanStage.EXECUCAO.value,
    ).count()
    execution = [{"label": day.isoformat(), "value": execution_count}] if execution_count else []
    recommended = sum(
        1
        for sprint in TdSprint.query.filter(
            TdSprint.tenant_id == tenant_id,
            TdSprint.kanban_stage == TdKanbanStage.PLANEJADA.value,
        ).all()
        if (sprint.goals_payload or {}).get("recomendada_onda1")
    )
    desafios = {
        "key": "desafios",
        "label": "Desafios em execução",
        "series": execution,
        **_ends(execution, ""),
    }
    if recommended:
        desafios["hint"] = (
            f"{recommended} recomendados pela DeXter para você iniciar"
            if not execution_count
            else f"{recommended} ainda recomendados para você iniciar"
        )
    return [
        {"key": "maturidade", "label": "Maturidade", "series": maturity, **_ends(maturity, "de 5")},
        {"key": "aulas", "label": "Aulas dadas", "series": aulas, **_ends(aulas, "%")},
        desafios,
        {
            "key": "ritmo",
            "label": "Resultados no ritmo",
            "series": ritmo,
            "value": on_pace if measured else None,
            "suffix": f"de {measured}",
        },
    ]


def _ends(series, suffix) -> dict[str, Any]:
    values = [item["value"] for item in series if item.get("value") is not None]
    return {"value": values[-1] if values else None, "suffix": suffix}


def _team(tenant_id: uuid.UUID, education: bool) -> dict[str, Any]:
    people = (
        Professional.query.filter(Professional.tenant_id == tenant_id, Professional.is_active.is_(True))
        .order_by(Professional.name.asc())
        .all()
    )
    squads = _active_squads(tenant_id)
    membership = _membership(squads)
    challenges = _challenges_by_person(squads)
    legacy = 0
    by_role: dict[str, dict[str, Any]] = {}
    allocated = overloaded = 0
    for person in people:
        role_value = person.role or ""
        label = display_role(role_value, education=education)
        if education and role_value not in EDUCATION_PROJECT_LABELS:
            legacy += 1
        squad_count = len(membership.get(str(person.id), set()))
        status = allocation_status(squad_count)
        if status == "Sobrecarregada":
            overloaded += 1
            allocated += 1
        elif status == "Alocada":
            allocated += 1
        bucket = by_role.setdefault(
            label, {"role": label, "total": 0, "allocated": 0, "overloaded": 0, "people": []}
        )
        bucket["total"] += 1
        if status != "Livre":
            bucket["allocated"] += 1
        if status == "Sobrecarregada":
            bucket["overloaded"] += 1
        bucket["people"].append(
            {
                "id": str(person.id),
                "name": person.name,
                "status": status,
                "challenges": challenges.get(str(person.id), []),
            }
        )
    order = list(EDUCATION_PROJECT_LABELS.values()) if education else list(BASE_ROLE_LABELS.values())
    roles = sorted(
        by_role.values(),
        key=lambda item: order.index(item["role"]) if item["role"] in order else 99,
    )
    from app.models.capacity_models import PROFESSIONAL_LICENSE_LIMIT
    from app.models.td_models import TdKanbanStage

    planned = TdSprint.query.filter(
        TdSprint.tenant_id == tenant_id,
        TdSprint.kanban_stage == TdKanbanStage.PLANEJADA.value,
    ).all()
    staffed = {
        squad.sprint_id
        for squad in SprintSquad.query.filter(SprintSquad.tenant_id == tenant_id).all()
    }
    without_squad = [sprint for sprint in planned if sprint.id not in staffed]
    return {
        "title": "Time da transformação" if education else "Equipe e alocação",
        "total": len(people),
        "allocated": allocated,
        "overloaded": overloaded,
        "free": len(people) - allocated,
        "licenses": {
            "used": len(people),
            "limit": PROFESSIONAL_LICENSE_LIMIT,
        },
        "unstaffed": len(without_squad),
        "unstaffed_titles": [sprint.title for sprint in without_squad[:3]],
        "roles": roles,
        "legacy_it_shown_as_other": legacy,
    }


def _active_squads(tenant_id):
    sprints = TdSprint.query.filter(
        TdSprint.tenant_id == tenant_id,
        TdSprint.kanban_stage.in_(list(_OPEN_SQUAD_STAGES)),
    ).all()
    if not sprints:
        return []
    return SprintSquad.query.filter(SprintSquad.sprint_id.in_([sprint.id for sprint in sprints])).all()


def _membership(squads) -> dict[str, set[str]]:
    people: dict[str, set[str]] = defaultdict(set)
    for squad in squads:
        ids = set(squad.all_professional_ids())
        for person_id in ids:
            if person_id:
                people[str(person_id)].add(str(squad.id))
    return people


def _challenges_by_person(squads) -> dict[str, list[dict[str, Any]]]:
    sprint_ids = [squad.sprint_id for squad in squads]
    sprints = {
        sprint.id: sprint
        for sprint in (TdSprint.query.filter(TdSprint.id.in_(sprint_ids)).all() if sprint_ids else [])
    }
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for squad in squads:
        sprint = sprints.get(squad.sprint_id)
        if sprint is None:
            continue
        item = {
            "id": str(sprint.id),
            "title": sprint.title,
            "stage": sprint.kanban_stage,
            "origin": _challenge_origin(sprint.origin_type),
        }
        for person_id in squad.all_professional_ids():
            if person_id:
                grouped[str(person_id)].append(item)
    return grouped


def _gemba_extra(tenant_id, moment) -> dict[str, Any]:
    tickets = KaizenTicket.query.filter(KaizenTicket.tenant_id == tenant_id).all()
    counts: dict[str, int] = defaultdict(int)
    concluded = 0
    for ticket in tickets:
        counts[ticket.workflow_stage] += 1
        updated = ticket.updated_at or ticket.created_at
        if ticket.workflow_stage == STAGE_CONCLUIDO and updated and updated.year == moment.year:
            concluded += 1
    start = (moment - timedelta(days=6)).date()
    points = (
        GembaPoint.query.filter(GembaPoint.tenant_id == tenant_id).order_by(GembaPoint.name.asc()).all()
    )
    restrictions = Restriction.query.filter(
        Restriction.tenant_id == tenant_id,
        Restriction.occurrence_date >= start,
    ).all()
    by_point: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in restrictions:
        if row.gemba_point_id and row.occurrence_date:
            by_point[str(row.gemba_point_id)][row.occurrence_date.isoformat()] += 1
    days = [(start + timedelta(days=offset)).isoformat() for offset in range(7)]
    return {
        "funnel": [{"stage": stage, "label": label, "count": counts.get(stage, 0)} for stage, label in _FUNNEL]
        + [{"stage": STAGE_CONCLUIDO, "label": "Concluídos no ano", "count": concluded}],
        "heatmap": {
            "days": days,
            "rows": [
                {
                    "id": str(point.id),
                    "name": point.name,
                    "counts": [by_point[str(point.id)].get(day, 0) for day in days],
                }
                for point in points
            ],
        },
    }


def _challenge_extra(tenant_id, board) -> dict[str, dict[str, Any]]:
    catalog = {item["id"]: item for item in _kr_rows(tenant_id)}
    by_id = {}
    for driver in board.get("drivers") or []:
        for objective in driver.get("objectives") or []:
            for kr in objective.get("key_results") or []:
                by_id[str(kr.get("id"))] = kr
    sprints = TdSprint.query.filter(TdSprint.tenant_id == tenant_id).all()
    squads = {}
    if sprints:
        squads = {
            str(squad.sprint_id): squad
            for squad in SprintSquad.query.filter(SprintSquad.sprint_id.in_([sprint.id for sprint in sprints])).all()
        }
    owners = {str(person.id): person.name for person in Professional.query.filter_by(tenant_id=tenant_id).all()}
    extra = {}
    for sprint in sprints:
        squad = squads.get(str(sprint.id))
        owner_id = str(squad.po_id) if squad and squad.po_id else None
        kr = by_id.get(str(sprint.linked_kr_id)) if sprint.linked_kr_id else None
        if kr is None and sprint.linked_kr_id:
            kr = catalog.get(str(sprint.linked_kr_id))
        description = (kr or {}).get("description") or ""
        extra[str(sprint.id)] = {
            "owner_name": owners.get(owner_id) if owner_id else None,
            "kr_code": (kr or {}).get("code"),
            "kr_text": description[:80] or None,
        }
    return extra


def _domain_label(tenant_id, domain_key) -> str | None:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    if framework is None:
        return None
    row = FrameworkDomain.query.filter_by(framework_id=framework.id, domain_key=domain_key).first()
    if row is None:
        return None
    return strip_parenthetical(row.name_doma, domain_key)


def _cell_questions(tenant_id, latest, dimension, domain) -> dict[str, list[dict[str, Any]]]:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    present: list[dict[str, Any]] = []
    future: list[dict[str, Any]] = []
    framework = resolve_framework_for_tenant(tenant_id)
    if framework is None or latest is None:
        return {"present": present, "future": future}
    from app.services.education_pairs import items_for_submission

    items = items_for_submission(
        latest,
        AssessmentItem.query.filter_by(framework_id=framework.id).all(),
    )
    responses = {
        row.assessment_item_id: row
        for row in AssessmentResponse.query.filter_by(submission_id=latest.id).all()
    }
    for item in items:
        meta = item.item_metadata or {}
        item_dimension = meta.get("dimension_key") or LEGACY_DIME_ID_TO_KEY.get(str(meta.get("legacy_id_dime") or meta.get("id_dime") or ""))
        legacy_dim = meta.get("legacy_id_dime") or meta.get("id_dime")
        if not item_dimension and legacy_dim not in (None, ""):
            try:
                item_dimension = LEGACY_DIME_ID_TO_KEY.get(int(legacy_dim))
            except (TypeError, ValueError):
                item_dimension = None
        item_domain = str(meta.get("domain_key") or meta.get("legacy_id_doma") or meta.get("id_doma") or "").lower()
        if item_dimension != dimension or item_domain != domain:
            continue
        answer = _answer_view(item, responses.get(item.id))
        kind = str(meta.get("prefu_ques") or "").upper()
        (future if kind == "F" else present).append(answer)
    return {"present": present, "future": future}


def _answer_view(item: AssessmentItem, response: AssessmentResponse | None) -> dict[str, Any]:
    options = _normalize_options(item.rubric_grades or item.options)
    selected = response.selected_value if response is not None else None
    chosen = None
    for option in options:
        option["selected"] = selected is not None and _same_grade(option.get("value"), selected)
        if option["selected"]:
            chosen = {
                "label": option["label"],
                "description": option["description"],
                "value": option["value"],
            }
    return {"id": str(item.id), "text": item.question_text, "selected": chosen, "scale": options}


def _normalize_options(raw) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        raw = raw.get("options") or raw.get("choices") or raw.get("grades") or []
    if not isinstance(raw, list):
        return []
    options = []
    for index, option in enumerate(raw):
        if isinstance(option, str):
            options.append({"value": index, "label": option, "description": None, "selected": False})
            continue
        if not isinstance(option, dict):
            continue
        value = option.get("grade", option.get("value", option.get("weight", option.get("grad_rubr", index))))
        options.append(
            {
                "value": value,
                "label": option.get("label") or option.get("label_rubr") or option.get("text") or option.get("name") or str(value),
                "description": option.get("description") or option.get("desc_rubr") or option.get("desc"),
                "selected": False,
            }
        )
    return options


def _same_grade(option_value, selected) -> bool:
    try:
        return abs(float(option_value) - float(selected)) < 0.001
    except (TypeError, ValueError):
        return str(option_value) == str(selected)


def _cell_blocks(tenant_id, dimension, domain) -> list[dict[str, Any]]:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    if framework is None:
        return []
    rows = (
        FrameworkBlock.query.filter_by(framework_id=framework.id)
        .order_by(FrameworkBlock.legacy_id_bloc.asc())
        .all()
    )
    payload = []
    for row in rows:
        dim_key = row.dimension.dimension_key if row.dimension else None
        dom_key = row.domain.domain_key if row.domain else None
        if dim_key != dimension or dom_key != domain:
            continue
        deliverables = list(row.deliverables or [])
        deliverables.sort(key=lambda item: ((item.legacy_id_derv is None), item.legacy_id_derv or 0))
        first = deliverables[0].name_derv if deliverables else None
        payload.append(
            {
                "id": str(row.id),
                "name": row.name_bloc,
                "description": row.desc_bloc,
                "first_deliverable": first,
            }
        )
    return payload


def _linked_challenges(tenant_id, kr_ids: set[str]) -> list[dict[str, Any]]:
    if not kr_ids:
        return []
    sprints = TdSprint.query.filter(TdSprint.tenant_id == tenant_id).all()
    activities = TdAtividade.query.filter(TdAtividade.tenant_id == tenant_id).all()
    via_activity = {str(row.sprint_id) for row in activities if str(row.key_result_id) in kr_ids}
    linked = []
    for sprint in sprints:
        if sprint.kanban_stage == TdKanbanStage.CONCLUIDA.value:
            continue
        if str(sprint.linked_kr_id) in kr_ids or str(sprint.id) in via_activity:
            linked.append(
                {
                    "id": str(sprint.id),
                    "title": sprint.title,
                    "origin": sprint.origin_type,
                    "stage": sprint.kanban_stage,
                }
            )
    return linked
