"""Quadro da trajetória: iniciativas do plano ativo e sugestões ainda não decididas."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from flask import g

from app.agents import run_agent
from app.core.td_constants import TD_FOCUS_ALERT_LIMIT
from app.database.models import AssessmentSubmission, FrameworkBlock, FrameworkDomain, TenantFramework, User, db
from app.models.capacity_models import SprintSquad
from app.models.dexter_models import DexterSuggestion
from app.models.kaizen_models import STAGE_CONCLUIDO, KaizenTicket
from app.models.okr_models import OkrCheckin, OkrKeyResult, OkrObjective
from app.models.td_models import TdAtividade, TdKanbanStage, TdOriginType, TdPlan, TdSprint
from app.services.manager_language import apply_swaps, format_decimal, manager_sentence, plain_label, plain_pair, squad_wait_hint
from app.services.sector_glossary import contains_forbidden, glossary_for_tenant
from app.services.value_proposal import check_value_proposal, write_value_proposal
from app.services.td_framework_gap_service import (
    DEFAULT_URGENCY_THRESHOLD,
    _justifications_by_pair,
    annotate_priority,
    priority_rule_summary,
)
from app.services.td_service import TdService

ORIGIN_LABEL = {
    TdOriginType.BASELINE.value: "Diagnóstico",
    TdOriginType.KAIZEN_EMERGENT.value: "Gemba",
    TdOriginType.SUGESTAO.value: "Sugestão",
    TdOriginType.GESTAO.value: "Gestão",
}
ORIGIN_COLOR = {
    "Diagnóstico": ("#dbeafe", "#1d4ed8"),
    "Gemba": ("#fef3c7", "#b45309"),
    "Sugestão": ("#dcfce7", "#166534"),
    "Gestão": ("#f1f3f0", "#33433a"),
}
FEITO_RECENTES = 6
OUT_OF_ORDER = "Escolhido pela escola fora da ordem da DeXter"
STALE_RULE = "Fora da regra atual: revisar ao atualizar a trajetória"
ACTIVITY_LABEL = {
    "Backlog": "Backlog",
    "Em_Andamento": "Em andamento",
    "Concluida": "Concluída",
    "Bloqueada": "Bloqueada",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _tenant_id() -> uuid.UUID:
    tenant_id = getattr(g, "tenant_id", None)
    if not tenant_id:
        raise PermissionError("Contexto de tenant ausente.")
    return tenant_id if isinstance(tenant_id, uuid.UUID) else uuid.UUID(str(tenant_id))


def _user_id() -> uuid.UUID | None:
    user_id = getattr(g, "user_id", None)
    if not user_id:
        return None
    return user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))


def _initials(name: str | None) -> str:
    parts = [part for part in str(name or "").replace(".", " ").split() if part and part != "—"]
    if not parts:
        return "?"
    return "".join(part[0] for part in parts[:2]).upper()


def _progress(sprint: TdSprint) -> int | None:
    rows = list(sprint.atividades or [])
    if not rows:
        raw = (sprint.goals_payload or {}).get("atividades_execucao") or []
        if not isinstance(raw, list) or not raw:
            return 0
        done = 0
        for item in raw:
            if not isinstance(item, dict):
                continue
            status = str(item.get("status") or "").lower()
            if item.get("done") or status in {"concluida", "concluída", "done"}:
                done += 1
        return round(100 * done / len(raw))
    done = sum(1 for row in rows if row.status == "Concluida")
    return round(100 * done / len(rows))


def _squad_names(sprint: TdSprint) -> list[str]:
    squad = SprintSquad.query.filter_by(sprint_id=sprint.id, tenant_id=sprint.tenant_id).first()
    if squad is None:
        return []
    names: list[str] = []
    for person in (squad.po, squad.sm, *(squad.members or [])):
        if person is not None and person.name and person.name not in names:
            names.append(person.name)
    return names


def _activities(sprint: TdSprint) -> list[dict[str, str]]:
    rows = list(sprint.atividades or [])
    if rows:
        return [
            {"title": row.title, "status": ACTIVITY_LABEL.get(row.status, row.status)}
            for row in rows[:6]
        ]
    raw = (sprint.goals_payload or {}).get("atividades_execucao") or []
    items = []
    if isinstance(raw, list):
        for item in raw[:6]:
            if not isinstance(item, dict):
                continue
            items.append(
                {
                    "title": str(item.get("title") or item.get("nome") or "Atividade"),
                    "status": ACTIVITY_LABEL.get(str(item.get("status") or "Backlog"), str(item.get("status") or "Backlog")),
                }
            )
    return items


def _kr_label(sprint: TdSprint) -> str | None:
    kr_id = sprint.linked_kr_id
    if kr_id is None:
        ids = sprint.resolved_kr_ids()
        kr_id = uuid.UUID(ids[0]) if ids else None
    if kr_id is None:
        return None
    kr = db.session.get(OkrKeyResult, kr_id)
    if kr is None or kr.tenant_id != sprint.tenant_id:
        return None
    glossary = glossary_for_tenant(sprint.tenant_id)
    return apply_swaps(kr.description, glossary)


def _origin_label(origin: str | None) -> str:
    return ORIGIN_LABEL.get(str(origin or ""), "Diagnóstico")


def _column(sprint: TdSprint, now: datetime | None = None) -> str | None:
    del now
    stage = sprint.kanban_stage
    goals = sprint.goals_payload or {}
    if (
        sprint.origin_type == TdOriginType.KAIZEN_EMERGENT.value
        and stage == TdKanbanStage.PLANEJADA.value
        and not goals.get("analisado")
    ):
        return "kaizen"
    if stage == TdKanbanStage.KAIZEN_ENTRADA.value:
        return "kaizen"
    if stage == TdKanbanStage.PLANEJADA.value:
        return "fazer"
    if stage == TdKanbanStage.EXECUCAO.value:
        return "fazendo"
    if stage == TdKanbanStage.CONCLUIDA.value:
        return "feito"
    return None


def _from_text(sprint: TdSprint) -> str:
    goals = sprint.goals_payload or {}
    glossary = glossary_for_tenant(sprint.tenant_id)
    origin = sprint.origin_type
    if origin == TdOriginType.SUGESTAO.value:
        return apply_swaps(str(goals.get("from_text") or sprint.description or "Sugestão da equipe."), glossary)
    if origin == TdOriginType.KAIZEN_EMERGENT.value:
        return apply_swaps(
            str(sprint.current_state_gap or sprint.description or "Subiu do Gemba."),
            glossary,
        )
    if origin == TdOriginType.GESTAO.value:
        return "Criado pela gestão, direto no quadro da trajetória."
    dimension = goals.get("dimension_name") or ""
    domain = goals.get("domain_name") or ""
    pair = plain_pair(dimension, domain) or plain_label(sprint.paneldx_domain) or "o diagnóstico"
    block = plain_label(apply_swaps(goals.get("name_bloc"), glossary)) if goals.get("name_bloc") else ""
    group = f" Grupo: {block}." if block else ""
    why = manager_sentence(sprint.current_state_gap or sprint.description or "Nasceu do diagnóstico.", glossary)
    return f"Nasceu do diagnóstico: {pair}.{group} {why}"


def _flag(sprint: TdSprint, column: str, squad: list[str]) -> str:
    if sprint.origin_type == TdOriginType.KAIZEN_EMERGENT.value and column == "kaizen":
        return "Subiu do Gemba"
    if column == "fazer" and not squad:
        return "Sem quem conduza"
    return ""


def _block_name(sprint: TdSprint) -> str:
    if sprint.framework_block_id:
        block = db.session.get(FrameworkBlock, sprint.framework_block_id)
        if block is not None and block.name_bloc:
            return plain_label(apply_swaps(block.name_bloc, glossary_for_tenant(sprint.tenant_id)))
    goals = sprint.goals_payload or {}
    raw = goals.get("name_bloc") or goals.get("metodo")
    return plain_label(apply_swaps(raw, glossary_for_tenant(sprint.tenant_id))) if raw else ""


def _card_from_sprint(sprint: TdSprint, column: str, *, out_of_order: bool = False) -> dict[str, Any]:
    squad = _squad_names(sprint)
    goals = sprint.goals_payload or {}
    owner = str(goals.get("owner_name") or (squad[0] if squad else "")).strip() or "Sem dono"
    pct = _progress(sprint)
    kr = _kr_label(sprint)
    origin = _origin_label(sprint.origin_type)
    glossary = glossary_for_tenant(sprint.tenant_id)
    reason = str(goals.get("priority_reason") or "").strip()
    if origin == "Gemba" and not reason:
        reason = _from_text(sprint)
    if origin == "Sugestão" and not reason:
        reason = _from_text(sprint)
    if goals.get("fora_da_regra"):
        reason = f"{reason} {STALE_RULE}".strip()
    if out_of_order:
        reason = f"{reason} {OUT_OF_ORDER}".strip()
    question = str(goals.get("como_poderiamos") or "").strip()
    metric = str(goals.get("metrica_de_sucesso") or "").strip()
    block = _block_name(sprint)
    proposal = _visible_proposal(goals, glossary, block)
    return {
        "id": str(sprint.id),
        "kind": "sprint",
        "column": column,
        "origin": origin,
        "origin_type": sprint.origin_type,
        "title": apply_swaps(sprint.title, glossary),
        "question": question,
        "metric": metric,
        "block": block,
        "block_id": str(sprint.framework_block_id) if sprint.framework_block_id else None,
        "priority_rank": goals.get("priority_rank"),
        "priority_reason": reason,
        "recomendada": bool(goals.get("recomendada_onda1")),
        "quadrante": goals.get("quadrante"),
        "theme": plain_pair(goals.get("dimension_name"), goals.get("domain_name")),
        "kr": kr or "Sem resultado-chave ainda",
        "kr_missing": kr is None,
        "kr_id": str(sprint.linked_kr_id) if sprint.linked_kr_id else None,
        "owner": owner,
        "initials": _initials(owner),
        "pct": pct,
        "flag": _flag(sprint, column, squad),
        "stage": sprint.kanban_stage,
        "from": _from_text(sprint),
        "squad": squad,
        "activities": _activities(sprint),
        "created_at": sprint.created_at.isoformat() if sprint.created_at else None,
        "updated_at": sprint.updated_at.isoformat() if sprint.updated_at else None,
        "execution_open": column in {"fazendo", "feito"},
        "proposed_title": (proposal or {}).get("title"),
        "proposed_question": (proposal or {}).get("question"),
        "proposed_metric": (proposal or {}).get("metric"),
        "proposal_unavailable": goals.get("proposal_status") == "unavailable" and not proposal,
        "needs_value_copy": not question or not metric,
    }


def _card_from_suggestion(row: DexterSuggestion, author: str | None) -> dict[str, Any]:
    when = row.created_at.strftime("%d/%m") if row.created_at else ""
    who = author or "alguém da equipe"
    return {
        "id": str(row.id),
        "kind": "suggestion",
        "column": "kaizen",
        "origin": "Sugestão",
        "origin_type": TdOriginType.SUGESTAO.value,
        "title": row.text,
        "question": "",
        "metric": "",
        "block": "",
        "block_id": None,
        "priority_rank": None,
        "priority_reason": f"Sugestão de {who}{f', em {when}' if when else ''}.",
        "kr": "Sem resultado-chave ainda",
        "kr_missing": True,
        "kr_id": None,
        "owner": who,
        "initials": _initials(who),
        "pct": None,
        "flag": "Nova",
        "stage": "Sugestões",
        "from": f"Sugestão de {who}, pelo painel da DeXter{f' em {when}' if when else ''}.",
        "squad": [],
        "activities": [],
        "text": row.text,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "execution_open": False,
    }


def _plain_theme(dimension: Any, domain: Any) -> str:
    return plain_pair(plain_label(str(dimension or "")), plain_label(str(domain or "")))


def _priority_index(tenant_id: uuid.UUID) -> dict[str, dict[str, Any]]:
    plan = TdPlan.query.filter_by(tenant_id=tenant_id, is_active=True).order_by(TdPlan.created_at.desc()).first()
    snapshot = (plan.survey_snapshot or {}) if plan else {}
    pares = [
        row for row in (snapshot.get("pares") or [])
        if row.get("quadrante") in {"agir_agora", "fortalecer"}
    ]
    if not pares:
        return {}
    threshold = snapshot.get("limiar_urgencia")
    annotated = annotate_priority(
        pares,
        threshold=float(threshold) if threshold is not None else DEFAULT_URGENCY_THRESHOLD,
    )
    index: dict[str, dict[str, Any]] = {}
    for row in annotated:
        index[_plain_theme(row.get("dimension_name"), row.get("domain_name"))] = row
    return index


def _fill_priority(card: dict[str, Any], sprint: TdSprint, index: dict[str, dict[str, Any]]) -> None:
    if card.get("priority_reason") or sprint.origin_type != TdOriginType.BASELINE.value:
        return
    goals = sprint.goals_payload or {}
    row = index.get(_plain_theme(goals.get("dimension_name"), goals.get("domain_name")))
    if row is None:
        row = index.get(str(card.get("theme") or ""))
    stored = card.get("priority_rank")
    if row is None:
        if stored:
            card["priority_reason"] = f"Nº {stored} · posição gravada na geração. Atualize a trajetória para recalcular o motivo."
        return
    computed = row.get("priority_rank")
    if stored and computed and int(stored) != int(computed):
        card["priority_reason"] = (
            f"Nº {stored} · posição gravada na geração. "
            "Atualize a trajetória para recalcular o motivo pela regra atual."
        )
        return
    if not stored:
        card["priority_rank"] = computed
    card["priority_reason"] = row.get("priority_reason") or ""
    if goals.get("fora_da_regra"):
        card["priority_reason"] = f"{card['priority_reason']} {STALE_RULE}".strip()


def _falas_index(tenant_id: uuid.UUID) -> dict[tuple[int, int], list[str]]:
    rows = (
        AssessmentSubmission.query.filter_by(tenant_id=tenant_id)
        .order_by(AssessmentSubmission.created_at.desc())
        .all()
    )
    for submission in rows:
        found = _justifications_by_pair(submission)
        if found:
            return found
    return {}


def _swap_pair_row(
    row: dict[str, Any],
    glossary: dict[str, Any],
    falas_index: dict[tuple[int, int], list[str]] | None = None,
) -> dict[str, Any]:
    copy = dict(row)
    if copy.get("dimension_name"):
        copy["dimension_name"] = apply_swaps(str(copy["dimension_name"]), glossary)
    if copy.get("domain_name"):
        copy["domain_name"] = apply_swaps(str(copy["domain_name"]), glossary)
    falas = [str(item).strip() for item in (copy.get("falas") or []) if str(item).strip()]
    if not falas and falas_index is not None:
        try:
            key = (int(copy.get("legacy_id_dime")), int(copy.get("legacy_id_doma")))
        except (TypeError, ValueError):
            key = None
        if key is not None:
            falas = list(falas_index.get(key) or [])
    copy["falas"] = [apply_swaps(text, glossary) for text in falas]
    return copy


def _active_sprints(tenant_id: uuid.UUID) -> list[TdSprint]:
    plan = TdPlan.query.filter_by(tenant_id=tenant_id, is_active=True).order_by(TdPlan.created_at.desc()).first()
    if plan is None:
        return []
    return TdSprint.query.filter_by(tenant_id=tenant_id, plan_id=plan.id).all()


def board_for_tenant(tenant_id: uuid.UUID | None = None) -> dict[str, Any]:
    tenant_id = tenant_id or _tenant_id()
    now = _now()
    week_start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    cards: list[dict[str, Any]] = []
    backlog_cards: list[dict[str, Any]] = []
    sprints = _active_sprints(tenant_id)
    backlog_ranks = [
        int((sprint.goals_payload or {}).get("priority_rank") or 999)
        for sprint in sprints
        if sprint.kanban_stage == TdKanbanStage.BACKLOG.value and sprint.origin_type == TdOriginType.BASELINE.value
    ]
    best_waiting = min(backlog_ranks) if backlog_ranks else None
    for sprint in sprints:
        if sprint.kanban_stage == TdKanbanStage.BACKLOG.value:
            card = _card_from_sprint(sprint, "backlog")
            if sprint.origin_type == TdOriginType.BASELINE.value:
                quadrant = (sprint.goals_payload or {}).get("quadrante")
                if quadrant not in {"agir_agora", "fortalecer"}:
                    card["priority_reason"] = f"{card.get('priority_reason') or ''} {STALE_RULE}".strip()
                    card["fora_da_regra"] = True
            backlog_cards.append(card)
            continue
        column = _column(sprint, now)
        if column is None:
            continue
        rank = (sprint.goals_payload or {}).get("priority_rank")
        out = (
            sprint.origin_type == TdOriginType.BASELINE.value
            and column in {"fazer", "fazendo"}
            and best_waiting is not None
            and rank is not None
            and int(rank) > best_waiting
        )
        cards.append(_card_from_sprint(sprint, column, out_of_order=out))
    priority_index = _priority_index(tenant_id)
    sprint_by_id = {str(sprint.id): sprint for sprint in sprints}
    for card in cards + backlog_cards:
        sprint = sprint_by_id.get(card["id"])
        if sprint is not None:
            _fill_priority(card, sprint, priority_index)
            if card.get("priority_reason") and OUT_OF_ORDER not in card["priority_reason"]:
                rank = card.get("priority_rank")
                waiting = [
                    int(item.get("priority_rank") or 999)
                    for item in backlog_cards
                    if item.get("origin") == "Diagnóstico" and item.get("priority_rank")
                ]
                if (
                    sprint.origin_type == TdOriginType.BASELINE.value
                    and card.get("column") in {"fazer", "fazendo"}
                    and waiting
                    and rank is not None
                    and int(rank) > min(waiting)
                ):
                    card["priority_reason"] = f"{card['priority_reason']} {OUT_OF_ORDER}".strip()
    backlog_cards.sort(key=lambda card: int(card.get("priority_rank") or 999))
    tickets = (
        KaizenTicket.query.filter(
            KaizenTicket.tenant_id == tenant_id,
            KaizenTicket.workflow_stage != STAGE_CONCLUIDO,
            KaizenTicket.escalated_to_sprint_id.is_(None),
        )
        .order_by(KaizenTicket.created_at.desc())
        .all()
    )
    for ticket in tickets:
        when = ticket.created_at.strftime("%d/%m") if ticket.created_at else ""
        cards.append(
            {
                "id": str(ticket.id),
                "kind": "kaizen",
                "column": "kaizen",
                "origin": "Gemba",
                "origin_type": TdOriginType.KAIZEN_EMERGENT.value,
                "title": ticket.title,
                "question": "",
                "metric": "",
                "block": "",
                "block_id": None,
                "priority_rank": None,
                "priority_reason": f"Subiu do Gemba{f' em {when}' if when else ''}: {ticket.description or ticket.title}",
                "kr": "Sem resultado-chave ainda",
                "kr_missing": True,
                "kr_id": None,
                "owner": "Kaizen",
                "initials": "KZ",
                "pct": None,
                "flag": "A analisar",
                "stage": ticket.workflow_stage,
                "from": ticket.description or ticket.title,
                "squad": [],
                "activities": [],
                "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
                "execution_open": False,
            }
        )

    suggestions = (
        DexterSuggestion.query.filter_by(tenant_id=tenant_id, status="nova")
        .order_by(DexterSuggestion.created_at.desc())
        .all()
    )
    authors = {
        user.id: user.name
        for user in User.query.filter(User.id.in_([row.user_id for row in suggestions] or [uuid.uuid4()])).all()
    }
    waiting = len(suggestions)
    week_new = 0
    for row in suggestions:
        if row.created_at and row.created_at >= week_start:
            week_new += 1
        cards.append(_card_from_suggestion(row, authors.get(row.user_id)))

    def count(origin: str | None = None, column: str | None = None) -> int:
        return sum(
            1
            for card in cards
            if (origin is None or card["origin"] == origin)
            and (column is None or card["column"] == column)
        )

    execution = [card for card in cards if card["column"] == "fazendo"]
    planned = [card for card in cards if card["column"] == "fazer"]
    without_squad = [card for card in planned if not card["squad"]]
    oldest_days = 0
    if without_squad:
        stamps = []
        for card in without_squad:
            if card.get("created_at"):
                stamps.append(datetime.fromisoformat(card["created_at"]))
        if stamps:
            oldest = min(stamps)
            oldest_days = max(0, (now - oldest).days)
    concluded_month = 0
    for sprint in _active_sprints(tenant_id):
        if sprint.kanban_stage != TdKanbanStage.CONCLUIDA.value:
            continue
        stamp = sprint.updated_at or sprint.created_at
        if stamp and stamp >= month_start:
            concluded_month += 1
    missing_kr = sum(1 for card in cards if card["kr_missing"])
    by_origin: dict[str, int] = {}
    for card in execution:
        by_origin[card["origin"]] = by_origin.get(card["origin"], 0) + 1
    origin_hint = ", ".join(
        f"{total} do {label.lower() if label != 'Sugestão' else 'painel'}"
        for label, total in by_origin.items()
    ) or "Nenhuma iniciativa em andamento"
    if by_origin:
        parts = []
        for label, total in by_origin.items():
            name = {"Diagnóstico": "diagnóstico", "Gemba": "Gemba", "Sugestão": "sugestão", "Gestão": "gestão"}.get(label, label)
            parts.append(f"{total} do {name}" if label != "Gemba" else f"{total} do Gemba")
        origin_hint = ", ".join(parts)

    feito = [card for card in cards if card["column"] == "feito"]
    feito.sort(key=lambda card: card.get("updated_at") or card.get("created_at") or "", reverse=True)
    focus_count = len(planned) + len(execution)
    threshold = DEFAULT_URGENCY_THRESHOLD
    plan = TdPlan.query.filter_by(tenant_id=tenant_id, is_active=True).order_by(TdPlan.created_at.desc()).first()
    if plan and (plan.survey_snapshot or {}).get("limiar_urgencia") is not None:
        threshold = float(plan.survey_snapshot["limiar_urgencia"])

    return {
        "cards": cards,
        "backlog": backlog_cards,
        "backlog_count": len(backlog_cards),
        "feito_recentes": FEITO_RECENTES,
        "feito_total": len(feito),
        "focus_alert": focus_count > TD_FOCUS_ALERT_LIMIT,
        "focus_limit": TD_FOCUS_ALERT_LIMIT,
        "priority_rule": priority_rule_summary(threshold),
        "blocks": _blocks_for_tenant(tenant_id),
        "badge": waiting,
        "filters": [
            {"key": "Todos", "label": "Todos", "count": len(cards)},
            {"key": "Diagnóstico", "label": "Diagnóstico", "count": count("Diagnóstico")},
            {"key": "Gemba", "label": "Gemba", "count": count("Gemba")},
            {"key": "Sugestão", "label": "Sugestão", "count": count("Sugestão")},
            {"key": "Gestão", "label": "Gestão", "count": count("Gestão")},
        ],
        "indicators": {
            "execution": {"value": len(execution), "hint": origin_hint},
            "planned": {
                "value": len(planned),
                "hint": squad_wait_hint(len(without_squad), oldest_days),
            },
            "suggestions_week": {"value": week_new, "hint": "Enviadas à DeXter esta semana"},
            "concluded_month": {"value": concluded_month, "hint": "Fechados no mês"},
            "missing_kr": {"value": missing_kr, "hint": "Ainda sem resultado-chave"},
        },
        "krs": _kr_groups(tenant_id),
    }


def _blocks_for_tenant(tenant_id: uuid.UUID) -> list[dict[str, Any]]:
    link = TenantFramework.query.filter_by(tenant_id=tenant_id, status="active").first()
    if link is None:
        return []
    rows = FrameworkBlock.query.filter_by(framework_id=link.framework_id).order_by(FrameworkBlock.name_bloc.asc()).all()
    items = []
    for block in rows:
        dimension = getattr(block, "dimension", None)
        domain = getattr(block, "domain", None)
        items.append(
            {
                "id": str(block.id),
                "name": block.name_bloc,
                "dimension": getattr(dimension, "name_dime", None),
                "domain": getattr(domain, "name_doma", None),
            }
        )
    return items


def _kr_groups(tenant_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = (
        db.session.query(OkrKeyResult, OkrObjective)
        .join(OkrObjective, OkrObjective.id == OkrKeyResult.objective_id)
        .filter(OkrKeyResult.tenant_id == tenant_id)
        .order_by(OkrObjective.description.asc(), OkrKeyResult.description.asc())
        .all()
    )
    groups: dict[str, dict[str, Any]] = {}
    for kr, objective in rows:
        key = str(objective.id)
        bucket = groups.get(key)
        if bucket is None:
            bucket = {"id": key, "label": objective.description, "items": []}
            groups[key] = bucket
        bucket["items"].append({"id": str(kr.id), "label": kr.description})
    return list(groups.values())


def _suggestion_or_404(tenant_id: uuid.UUID, suggestion_id: str) -> DexterSuggestion:
    try:
        wanted = uuid.UUID(str(suggestion_id))
    except (TypeError, ValueError) as exc:
        raise ValueError("Sugestão inválida.") from exc
    row = db.session.get(DexterSuggestion, wanted)
    if row is None or row.tenant_id != tenant_id:
        raise ValueError("Sugestão não encontrada.")
    return row


def _require_block(tenant_id: uuid.UUID, payload: dict[str, Any], kr: OkrKeyResult | None) -> str:
    block_id = str(payload.get("block_id") or payload.get("framework_block_id") or "").strip()
    if not block_id and kr is not None and kr.framework_block_id:
        block_id = str(kr.framework_block_id)
    if not block_id:
        raise ValueError("A iniciativa precisa de um bloco de construção.")
    TdService()._require_framework_block(tenant_id, block_id)
    return block_id


def _assert_value_title(tenant_id: uuid.UUID, title: str) -> None:
    glossary = glossary_for_tenant(tenant_id)
    terms = list(glossary.get("forbidden_title_terms") or [])
    if contains_forbidden(title, terms):
        raise ValueError("O título diz o valor que a iniciativa cria, sem nome de tecnologia.")


def transform_suggestion(suggestion_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    tenant_id = _tenant_id()
    row = _suggestion_or_404(tenant_id, suggestion_id)
    if row.status != "nova":
        raise ValueError("Esta sugestão já foi decidida.")
    title = str(payload.get("title") or row.text).strip()
    if not title:
        raise ValueError("A iniciativa precisa de um título.")
    _assert_value_title(tenant_id, title)
    kr_id = str(payload.get("kr_id") or "").strip() or None
    owner = str(payload.get("owner_name") or "").strip() or None
    if not kr_id:
        raise ValueError("A iniciativa precisa de um resultado-chave.")
    if not owner:
        raise ValueError("A iniciativa precisa de um dono.")
    author = db.session.get(User, row.user_id)
    when = row.created_at.strftime("%d/%m") if row.created_at else ""
    who = author.name if author else "alguém da equipe"
    kr = db.session.get(OkrKeyResult, uuid.UUID(kr_id))
    if kr is None or kr.tenant_id != tenant_id:
        raise ValueError("Resultado-chave inválido.")
    block_id = _require_block(tenant_id, payload, kr)
    domain = kr.domain_key or "geral"
    sprint = _insert_sprint(
        tenant_id,
        title=title,
        description=row.text,
        domain=domain,
        origin=TdOriginType.SUGESTAO.value,
        stage=TdKanbanStage.PLANEJADA.value,
        kr_id=kr_id,
        block_id=block_id,
        origin_ref_id=row.id,
        goals={
            "owner_name": owner,
            "from_text": f"Sugestão de {who}, pelo painel da DeXter{f' em {when}' if when else ''}.",
            "suggestion_id": str(row.id),
            "analisado": True,
            "como_poderiamos": str(payload.get("question") or payload.get("como_poderiamos") or "").strip(),
            "metrica_de_sucesso": str(payload.get("metric") or payload.get("metrica_de_sucesso") or "").strip(),
        },
    )
    row.status = "transformada"
    row.sprint_id = sprint.id
    row.decided_by = _user_id()
    row.decided_at = _now()
    db.session.commit()
    return {"suggestion": row.to_dict(), "sprint": sprint.to_dict()}


def discard_suggestion(suggestion_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    tenant_id = _tenant_id()
    row = _suggestion_or_404(tenant_id, suggestion_id)
    if row.status != "nova":
        raise ValueError("Esta sugestão já foi decidida.")
    reason = str(payload.get("reason") or payload.get("discard_reason") or "").strip()
    if not reason:
        raise ValueError("Diga o motivo para descartar a sugestão.")
    row.status = "descartada"
    row.discard_reason = reason
    row.decided_by = _user_id()
    row.decided_at = _now()
    db.session.commit()
    return {"suggestion": row.to_dict()}


def create_challenge(payload: dict[str, Any]) -> dict[str, Any]:
    tenant_id = _tenant_id()
    title = str(payload.get("title") or "").strip()
    if not title:
        raise ValueError("A iniciativa precisa de um título.")
    _assert_value_title(tenant_id, title)
    kr_id = str(payload.get("kr_id") or "").strip() or None
    owner = str(payload.get("owner_name") or "").strip() or None
    kr = None
    domain = "geral"
    if kr_id:
        kr = db.session.get(OkrKeyResult, uuid.UUID(kr_id))
        if kr is None or kr.tenant_id != tenant_id:
            raise ValueError("Resultado-chave inválido.")
        domain = kr.domain_key or domain
    block_id = _require_block(tenant_id, payload, kr)
    sprint = _insert_sprint(
        tenant_id,
        title=title,
        description=None,
        domain=domain,
        origin=TdOriginType.GESTAO.value,
        stage=TdKanbanStage.PLANEJADA.value,
        kr_id=kr_id,
        block_id=block_id,
        origin_ref_id=None,
        goals={
            "owner_name": owner,
            "como_poderiamos": str(payload.get("question") or "").strip(),
            "metrica_de_sucesso": str(payload.get("metric") or "").strip(),
            "analisado": True,
        },
    )
    db.session.commit()
    return {"sprint": sprint.to_dict()}


def _insert_sprint(
    tenant_id: uuid.UUID,
    *,
    title: str,
    description: str | None,
    domain: str,
    origin: str,
    stage: str,
    kr_id: str | None,
    block_id: str | None,
    origin_ref_id: uuid.UUID | None,
    goals: dict[str, Any],
) -> TdSprint:
    plan = TdService()._resolve_plan_for_write(None)
    block_uuid = None
    if block_id:
        block_uuid = TdService()._require_framework_block(tenant_id, block_id)
    sprint = TdSprint(
        tenant_id=tenant_id,
        plan_id=plan.id,
        title=title,
        description=description,
        paneldx_domain=domain,
        origin_type=origin,
        kanban_stage=stage,
        goals_payload=goals,
        framework_block_id=block_uuid,
        linked_kr_id=uuid.UUID(kr_id) if kr_id else None,
        origin_ref_id=origin_ref_id,
    )
    db.session.add(sprint)
    db.session.flush()
    return sprint


def _sprint_or_404(tenant_id: uuid.UUID, sprint_id: str) -> TdSprint:
    try:
        wanted = uuid.UUID(str(sprint_id))
    except (TypeError, ValueError) as exc:
        raise ValueError("Iniciativa inválida.") from exc
    sprint = db.session.get(TdSprint, wanted)
    if sprint is None or sprint.tenant_id != tenant_id:
        raise ValueError("Iniciativa não encontrada.")
    return sprint


def assert_drag(kind: str, current: str, target: str) -> None:
    if kind in {"suggestion", "kaizen"} and target in {"fazendo", "feito", "execucao", "concluido"}:
        raise ValueError("Não dá para pular do Kaizen para Fazendo.")
    if kind in {"suggestion", "kaizen"}:
        raise ValueError("Do Kaizen, a iniciativa só sai pela análise.")
    if current == "kaizen":
        raise ValueError("Do Kaizen, a iniciativa só sai pela análise.")
    allowed = {
        ("fazer", "fazendo"),
        ("fazendo", "fazer"),
        ("fazendo", "feito"),
        ("planejado", "execucao"),
        ("execucao", "planejado"),
        ("execucao", "concluido"),
    }
    if (current, target) not in allowed:
        raise ValueError("Essa passagem não é permitida.")


def conclusion_gaps(sprint: TdSprint) -> dict[str, Any]:
    goals = sprint.goals_payload or {}
    dod = goals.get("dod") or {}
    checks = goals.get("dod_checks") or {}
    criteria = []
    for group in ("required", "context_education"):
        for text in dod.get(group) or []:
            criteria.append((group, str(text)))
    unchecked = [text for group, text in criteria if not (checks.get(group) or {}).get(text)]
    activities = TdAtividade.query.filter_by(sprint_id=sprint.id, tenant_id=sprint.tenant_id).all()
    open_activities = [row for row in activities if row.status != "Concluida"]
    last_checkin = None
    kr_id = sprint.linked_kr_id
    if kr_id is not None:
        row = (
            OkrCheckin.query.filter_by(tenant_id=sprint.tenant_id, ref_id=kr_id)
            .order_by(OkrCheckin.recorded_at.desc())
            .first()
        )
        if row is not None and row.recorded_at:
            last_checkin = row.recorded_at.isoformat()
    squad = _squad_names(sprint)
    owner = str(goals.get("owner_name") or (squad[0] if squad else "")).strip()
    return {
        "open_activities": len(open_activities),
        "activities_total": len(activities),
        "unchecked_criteria": len(unchecked),
        "criteria_total": len(criteria),
        "last_checkin": last_checkin,
        "has_owner": bool(owner),
    }


def move_challenge(sprint_id: str, target: str, *, confirm: bool = False, reason: str = "") -> dict[str, Any]:
    tenant_id = _tenant_id()
    sprint = _sprint_or_404(tenant_id, sprint_id)
    current = _column(sprint)
    if current is None:
        raise ValueError("Esta iniciativa não está no quadro.")
    aliases = {"execucao": "fazendo", "planejado": "fazer", "concluido": "feito"}
    target = aliases.get(target, target)
    allowed = {
        ("fazer", "fazendo"),
        ("fazendo", "fazer"),
        ("fazendo", "feito"),
    }
    if current == "kaizen":
        raise ValueError("Do Kaizen, a iniciativa só sai pela análise.")
    if (current, target) not in allowed:
        raise ValueError("Essa passagem não é permitida.")
    if target == "fazer" and not confirm:
        raise ValueError("Confirme para voltar a iniciativa a A fazer.")
    if target == "feito" and not confirm:
        raise ValueError("Confirme para concluir a iniciativa.")
    if target == "feito" and not str(reason or "").strip():
        raise ValueError("Diga o motivo para concluir a iniciativa.")
    stage = {
        "fazendo": TdKanbanStage.EXECUCAO.value,
        "fazer": TdKanbanStage.PLANEJADA.value,
        "feito": TdKanbanStage.CONCLUIDA.value,
    }[target]
    if target == "feito":
        goals = dict(sprint.goals_payload or {})
        user = db.session.get(User, g.user_id) if getattr(g, "user_id", None) else None
        goals["concluded_by"] = (user.name if user is not None else "") or "gestor"
        goals["concluded_reason"] = str(reason).strip()
        goals["concluded_at"] = datetime.now(timezone.utc).isoformat()
        sprint.goals_payload = goals
        db.session.commit()
    updated = TdService().update_sprint(str(sprint.id), {"kanban_stage": stage})
    return {"sprint": updated.to_dict()}


def start_challenge(sprint_id: str) -> dict[str, Any]:
    return move_challenge(sprint_id, "fazendo", confirm=True)


def conclude_challenge(sprint_id: str, reason: str = "") -> dict[str, Any]:
    return move_challenge(sprint_id, "feito", confirm=True, reason=reason)


def place_on_board(sprint_id: str, on_board: bool) -> dict[str, Any]:
    tenant_id = _tenant_id()
    sprint = _sprint_or_404(tenant_id, sprint_id)
    if sprint.origin_type != TdOriginType.BASELINE.value:
        raise ValueError("Só a iniciativa do diagnóstico volta ao backlog.")
    if sprint.kanban_stage not in {TdKanbanStage.BACKLOG.value, TdKanbanStage.PLANEJADA.value}:
        raise ValueError("Em andamento ou feita, a iniciativa não muda de lugar por esta chave.")
    sprint.kanban_stage = TdKanbanStage.PLANEJADA.value if on_board else TdKanbanStage.BACKLOG.value
    db.session.commit()
    return {"sprint": sprint.to_dict()}


def analyze_kaizen(card_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    tenant_id = _tenant_id()
    exit_name = str(payload.get("exit") or payload.get("saida") or "").strip()
    if exit_name not in {"iniciativa", "padrao", "descartar"}:
        raise ValueError("Escolha uma das três saídas da análise.")
    suggestion = DexterSuggestion.query.filter_by(id=_maybe_uuid(card_id), tenant_id=tenant_id).first()
    if suggestion is not None:
        if exit_name == "descartar":
            return discard_suggestion(card_id, payload)
        if exit_name != "iniciativa":
            raise ValueError("A sugestão vira iniciativa ou é descartada.")
        return transform_suggestion(card_id, payload)
    ticket = KaizenTicket.query.filter_by(id=_maybe_uuid(card_id), tenant_id=tenant_id).first()
    if ticket is not None:
        return _analyze_ticket(ticket, exit_name, payload)
    sprint = _sprint_or_404(tenant_id, card_id)
    if _column(sprint) != "kaizen":
        raise ValueError("Esta iniciativa já saiu do Kaizen.")
    if exit_name == "descartar":
        reason = str(payload.get("reason") or "").strip()
        if not reason:
            raise ValueError("Diga o motivo para descartar.")
        goals = dict(sprint.goals_payload or {})
        goals["descartado"] = True
        goals["discard_reason"] = reason
        sprint.goals_payload = goals
        sprint.kanban_stage = TdKanbanStage.CONCLUIDA.value
        db.session.commit()
        return {"sprint": sprint.to_dict()}
    if exit_name == "padrao":
        pattern = str(payload.get("pattern") or payload.get("padrao") or "").strip()
        if not pattern:
            raise ValueError("Descreva o padrão novo.")
        goals = dict(sprint.goals_payload or {})
        goals["padrao"] = pattern
        goals["analisado"] = True
        sprint.goals_payload = goals
        sprint.kanban_stage = TdKanbanStage.CONCLUIDA.value
        db.session.commit()
        return {"sprint": sprint.to_dict()}
    title = str(payload.get("title") or sprint.title).strip()
    _assert_value_title(tenant_id, title)
    kr_id = str(payload.get("kr_id") or sprint.linked_kr_id or "").strip() or None
    owner = str(payload.get("owner_name") or "").strip()
    if not kr_id or not owner:
        raise ValueError("Virar iniciativa pede resultado-chave e dono.")
    kr = db.session.get(OkrKeyResult, uuid.UUID(kr_id))
    if kr is None or kr.tenant_id != tenant_id:
        raise ValueError("Resultado-chave inválido.")
    block_id = _require_block(tenant_id, payload, kr)
    sprint.title = title
    sprint.linked_kr_id = kr.id
    sprint.framework_block_id = uuid.UUID(block_id)
    sprint.kanban_stage = TdKanbanStage.PLANEJADA.value
    goals = dict(sprint.goals_payload or {})
    goals["analisado"] = True
    goals["owner_name"] = owner
    goals["como_poderiamos"] = str(payload.get("question") or "").strip()
    goals["metrica_de_sucesso"] = str(payload.get("metric") or "").strip()
    sprint.goals_payload = goals
    db.session.commit()
    return {"sprint": sprint.to_dict()}


def _analyze_ticket(ticket: KaizenTicket, exit_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    if exit_name == "descartar":
        reason = str(payload.get("reason") or "").strip()
        if not reason:
            raise ValueError("Diga o motivo para descartar.")
        analysis = dict(ticket.root_cause_analysis or {})
        analysis["discard_reason"] = reason
        ticket.root_cause_analysis = analysis
        ticket.workflow_stage = STAGE_CONCLUIDO
        db.session.commit()
        return {"ticket": ticket.to_dict()}
    if exit_name == "padrao":
        pattern = str(payload.get("pattern") or "").strip()
        if not pattern:
            raise ValueError("Descreva o padrão novo.")
        ticket.standardization_action = pattern
        ticket.workflow_stage = STAGE_CONCLUIDO
        db.session.commit()
        return {"ticket": ticket.to_dict()}
    created = create_challenge(
        {
            "title": payload.get("title") or ticket.title,
            "kr_id": payload.get("kr_id"),
            "owner_name": payload.get("owner_name"),
            "block_id": payload.get("block_id"),
            "question": payload.get("question"),
            "metric": payload.get("metric"),
        }
    )
    ticket.escalated_to_sprint_id = uuid.UUID(created["sprint"]["id"])
    ticket.workflow_stage = STAGE_CONCLUIDO
    db.session.commit()
    return created


def _maybe_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


def challenge_detail(sprint_id: str) -> dict[str, Any]:
    tenant_id = _tenant_id()
    sprint = _sprint_or_404(tenant_id, sprint_id)
    column = _column(sprint) or ("backlog" if sprint.kanban_stage == TdKanbanStage.BACKLOG.value else None)
    if column is None:
        raise ValueError("Iniciativa não encontrada no quadro.")
    card = _card_from_sprint(sprint, column)
    _fill_priority(card, sprint, _priority_index(tenant_id))
    plan = db.session.get(TdPlan, sprint.plan_id) if sprint.plan_id else None
    threshold = DEFAULT_URGENCY_THRESHOLD
    if plan and (plan.survey_snapshot or {}).get("limiar_urgencia") is not None:
        threshold = float(plan.survey_snapshot["limiar_urgencia"])
    kr = None
    kr_id = sprint.linked_kr_id
    if kr_id is None:
        ids = sprint.resolved_kr_ids()
        kr_id = uuid.UUID(ids[0]) if ids else None
    if kr_id is not None:
        row = db.session.get(OkrKeyResult, kr_id)
        if row is not None and row.tenant_id == tenant_id:
            checks = (
                OkrCheckin.query.filter_by(tenant_id=tenant_id, ref_id=row.id)
                .order_by(OkrCheckin.recorded_at.asc())
                .all()
            )
            kr = {
                "id": str(row.id),
                "description": apply_swaps(row.description, glossary_for_tenant(tenant_id)),
                "current_value": row.current_value,
                "start_value": row.start_value,
                "target_value": row.target_value,
                "metric_unit": row.metric_unit,
                "progress_pct": row.progress_pct(),
                "checkins": [
                    {
                        "value": item.value,
                        "recorded_at": item.recorded_at.isoformat() if item.recorded_at else None,
                    }
                    for item in checks
                ],
            }
    goals = sprint.goals_payload or {}
    glossary = glossary_for_tenant(tenant_id)
    deliverable = goals.get("derv_defi") or goals.get("name_derv") or ""
    method = goals.get("derv_comp") or goals.get("metodo") or ""
    return {
        "card": card,
        "sprint": sprint.to_dict(),
        "kr": kr,
        "deliverable": manager_sentence(plain_label(deliverable), glossary) if deliverable else "",
        "method": manager_sentence(method, glossary) if method else "",
        "execution_open": column in {"fazendo", "feito"},
        "priority_rule": priority_rule_summary(threshold),
        "conclusion": conclusion_gaps(sprint),
    }


def _visible_proposal(goals: dict[str, Any], glossary: dict[str, Any], block: str) -> dict[str, str] | None:
    stored = {
        "title": str(goals.get("proposed_title") or "").strip(),
        "question": str(goals.get("proposed_question") or "").strip(),
        "metric": str(goals.get("proposed_metric") or "").strip(),
    }
    if not stored["title"]:
        return None
    if check_value_proposal(stored, glossary, block_name=block):
        return None
    return stored


def _proposal_falas(sprint: TdSprint, goals: dict[str, Any]) -> list[str]:
    falas = [str(item).strip() for item in (goals.get("falas") or []) if str(item).strip()]
    if falas:
        return falas
    dime = goals.get("legacy_id_dime") or goals.get("dimension_num")
    doma = goals.get("legacy_id_doma")
    if doma is None and goals.get("domain_key"):
        domain = FrameworkDomain.query.filter_by(
            framework_id=_framework_id(sprint.tenant_id),
            domain_key=goals.get("domain_key"),
        ).first()
        if domain is not None:
            doma = domain.legacy_id_doma
    try:
        key = (int(dime), int(doma))
    except (TypeError, ValueError):
        return []
    return list(_falas_index(sprint.tenant_id).get(key) or [])


def _framework_id(tenant_id: uuid.UUID) -> str | None:
    row = TenantFramework.query.filter_by(tenant_id=tenant_id, status="active").first()
    return row.framework_id if row is not None else None


def _proposal_context(sprint: TdSprint) -> dict[str, Any]:
    goals = sprint.goals_payload or {}
    glossary = glossary_for_tenant(sprint.tenant_id)
    urgency = goals.get("score_futuro")
    practice = goals.get("score_presente")
    return {
        "glossary": glossary,
        "sector": glossary.get("organization_label") or "",
        "theme": plain_pair(goals.get("dimension_name"), goals.get("domain_name")),
        "urgency": format_decimal(urgency) if urgency is not None else "",
        "practice": format_decimal(practice) if practice is not None else "",
        "title": sprint.title,
        "why": _from_text(sprint),
        "deliverable": goals.get("derv_defi") or goals.get("name_derv") or "",
        "method": goals.get("derv_comp") or goals.get("metodo") or "",
        "falas": _proposal_falas(sprint, goals),
        "block": _block_name(sprint),
    }


def _store_proposal(sprint: TdSprint, proposal: dict[str, str] | None, *, unavailable: bool) -> None:
    goals = dict(sprint.goals_payload or {})
    if proposal:
        goals["proposed_title"] = proposal["title"]
        goals["proposed_question"] = proposal["question"]
        goals["proposed_metric"] = proposal["metric"]
        goals["proposal_status"] = "ok"
    else:
        goals.pop("proposed_title", None)
        goals.pop("proposed_question", None)
        goals.pop("proposed_metric", None)
        goals["proposal_status"] = "unavailable" if unavailable else goals.get("proposal_status")
    sprint.goals_payload = goals
    db.session.commit()


def propose_value_copy(sprint_id: str, *, again: bool = False, invoke=None) -> dict[str, Any]:
    tenant_id = _tenant_id()
    sprint = _sprint_or_404(tenant_id, sprint_id)
    goals = dict(sprint.goals_payload or {})
    glossary = glossary_for_tenant(tenant_id)
    block = _block_name(sprint)
    cached = _visible_proposal(goals, glossary, block)
    if cached and not again:
        return {"sprint": sprint.to_dict(), "proposal": cached, "unavailable": False}
    if not again and goals.get("proposal_status") == "unavailable":
        return {"sprint": sprint.to_dict(), "proposal": None, "unavailable": True}

    def _invoke(prompt: str, max_tokens: int = 500, temperature: float = 0.3) -> str:
        if invoke is not None:
            return invoke(prompt, max_tokens=max_tokens, temperature=temperature)
        return run_agent(
            "estrategico",
            "proposta_valor",
            prompt=prompt,
            max_tokens=max_tokens,
            temperature=temperature,
        )

    result = write_value_proposal(_proposal_context(sprint), _invoke)
    if result["ok"]:
        _store_proposal(sprint, result["proposal"], unavailable=False)
        return {"sprint": sprint.to_dict(), "proposal": result["proposal"], "unavailable": False}
    _store_proposal(sprint, None, unavailable=True)
    return {"sprint": sprint.to_dict(), "proposal": None, "unavailable": True}


def accept_value_copy(sprint_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    tenant_id = _tenant_id()
    sprint = _sprint_or_404(tenant_id, sprint_id)
    title = str(payload.get("title") or "").strip()
    if not title:
        raise ValueError("A iniciativa precisa de um título.")
    _assert_value_title(tenant_id, title)
    sprint.title = title
    goals = dict(sprint.goals_payload or {})
    goals["como_poderiamos"] = str(payload.get("question") or goals.get("proposed_question") or "").strip()
    goals["metrica_de_sucesso"] = str(payload.get("metric") or goals.get("proposed_metric") or "").strip()
    goals.pop("proposed_title", None)
    goals.pop("proposed_question", None)
    goals.pop("proposed_metric", None)
    goals.pop("proposal_status", None)
    sprint.goals_payload = goals
    db.session.commit()
    return {"sprint": sprint.to_dict()}


def plan_board_for_tenant(tenant_id: uuid.UUID | None = None) -> dict[str, Any]:
    tenant_id = tenant_id or _tenant_id()
    board = board_for_tenant(tenant_id)
    plan = TdPlan.query.filter_by(tenant_id=tenant_id, is_active=True).order_by(TdPlan.created_at.desc()).first()
    snapshot = (plan.survey_snapshot or {}) if plan else {}
    items = []
    for sprint in _active_sprints(tenant_id):
        if sprint.origin_type != TdOriginType.BASELINE.value:
            continue
        column = _column(sprint) or ("backlog" if sprint.kanban_stage == TdKanbanStage.BACKLOG.value else None)
        if column is None:
            continue
        card = _card_from_sprint(sprint, column)
        _fill_priority(card, sprint, _priority_index(tenant_id))
        state = {
            "backlog": "Backlog",
            "fazer": "No quadro",
            "fazendo": "Fazendo",
            "feito": "Feito",
            "kaizen": "Kaizen",
        }.get(column, column)
        card["state"] = state
        card["selector"] = column in {"backlog", "fazer"}
        items.append(card)
    items.sort(key=lambda card: int(card.get("priority_rank") or 999))
    glossary = glossary_for_tenant(tenant_id)
    falas_index = _falas_index(tenant_id)
    return {
        "pares": [_swap_pair_row(row, glossary, falas_index) for row in (snapshot.get("pares") or [])],
        "pontos_a_sustentar": [_swap_pair_row(row, glossary, falas_index) for row in (snapshot.get("pontos_a_sustentar") or [])],
        "sem_urgencia_agora": [_swap_pair_row(row, glossary, falas_index) for row in (snapshot.get("sem_urgencia_agora") or [])],
        "items": items,
        "priority_rule": board.get("priority_rule"),
        "generated_at": plan.created_at.isoformat() if plan and plan.created_at else None,
    }
