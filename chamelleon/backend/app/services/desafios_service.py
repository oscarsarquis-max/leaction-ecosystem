"""Quadro de Desafios: sprints do plano ativo e sugestões ainda não decididas."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from flask import g

from app.database.models import User, db
from app.models.capacity_models import SprintSquad
from app.models.dexter_models import DexterSuggestion
from app.models.okr_models import OkrKeyResult, OkrObjective
from app.models.td_models import TdAtividade, TdKanbanStage, TdOriginType, TdPlan, TdSprint
from app.services.manager_language import apply_swaps, plain_label, plain_pair, squad_wait_hint
from app.services.sector_glossary import glossary_for_tenant
from app.services.td_service import TdService

ORIGIN_LABEL = {
    TdOriginType.BASELINE.value: "Roadmap",
    TdOriginType.KAIZEN_EMERGENT.value: "Gemba",
    TdOriginType.SUGESTAO.value: "Sugestão",
    TdOriginType.GESTAO.value: "Gestão",
}
ORIGIN_COLOR = {
    "Roadmap": ("#dbeafe", "#1d4ed8"),
    "Gemba": ("#fef3c7", "#b45309"),
    "Sugestão": ("#dcfce7", "#166534"),
    "Gestão": ("#f1f3f0", "#33433a"),
}
PLANNED = {TdKanbanStage.PLANEJADA.value, TdKanbanStage.KAIZEN_ENTRADA.value}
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
    return ORIGIN_LABEL.get(str(origin or ""), "Roadmap")


def _column(sprint: TdSprint, now: datetime) -> str | None:
    stage = sprint.kanban_stage
    if stage in PLANNED:
        return "planejado"
    if stage == TdKanbanStage.EXECUCAO.value:
        return "execucao"
    if stage == TdKanbanStage.CONCLUIDA.value:
        stamp = sprint.updated_at or sprint.created_at
        if stamp is not None and stamp >= now - timedelta(days=30):
            return "concluido"
        return None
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
        return "Criado pela gestão, direto no quadro de Desafios."
    dimension = goals.get("dimension_name") or ""
    domain = goals.get("domain_name") or ""
    pair = plain_pair(dimension, domain) or plain_label(sprint.paneldx_domain) or "o diagnóstico"
    block = plain_label(apply_swaps(goals.get("name_bloc"), glossary)) if goals.get("name_bloc") else ""
    group = f" Grupo: {block}." if block else ""
    why = apply_swaps(sprint.current_state_gap or sprint.description or "Nasceu do diagnóstico.", glossary)
    return f"Nasceu do diagnóstico: {pair}.{group} {why}"


def _flag(sprint: TdSprint, column: str, squad: list[str]) -> str:
    if sprint.origin_type == TdOriginType.KAIZEN_EMERGENT.value and column == "planejado":
        return "Subiu do Gemba"
    if column == "planejado" and not squad:
        return "Sem quem conduza"
    return ""


def _card_from_sprint(sprint: TdSprint, column: str) -> dict[str, Any]:
    squad = _squad_names(sprint)
    goals = sprint.goals_payload or {}
    owner = str(goals.get("owner_name") or (squad[0] if squad else "")).strip() or "Sem dono"
    pct = _progress(sprint)
    kr = _kr_label(sprint)
    origin = _origin_label(sprint.origin_type)
    return {
        "id": str(sprint.id),
        "kind": "sprint",
        "column": column,
        "origin": origin,
        "origin_type": sprint.origin_type,
        "title": apply_swaps(sprint.title, glossary_for_tenant(sprint.tenant_id)),
        "kr": kr or "Sem KR ainda",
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
    }


def _card_from_suggestion(row: DexterSuggestion, author: str | None) -> dict[str, Any]:
    when = row.created_at.strftime("%d/%m") if row.created_at else ""
    who = author or "alguém da equipe"
    return {
        "id": str(row.id),
        "kind": "suggestion",
        "column": "sugestoes",
        "origin": "Sugestão",
        "origin_type": TdOriginType.SUGESTAO.value,
        "title": row.text,
        "kr": "Sem KR ainda",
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
    }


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
    backlog = 0
    for sprint in _active_sprints(tenant_id):
        if sprint.kanban_stage == TdKanbanStage.BACKLOG.value:
            backlog += 1
            continue
        column = _column(sprint, now)
        if column is None:
            continue
        cards.append(_card_from_sprint(sprint, column))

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

    execution = [card for card in cards if card["column"] == "execucao"]
    planned = [card for card in cards if card["column"] == "planejado"]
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
    ) or "Nenhum desafio em execução"
    if by_origin:
        parts = []
        for label, total in by_origin.items():
            name = {"Roadmap": "roadmap", "Gemba": "Gemba", "Sugestão": "sugestão", "Gestão": "gestão"}.get(label, label)
            parts.append(f"{total} do {name}" if label != "Gemba" else f"{total} do Gemba")
        origin_hint = ", ".join(parts)

    return {
        "cards": cards,
        "backlog_count": backlog,
        "badge": waiting,
        "filters": [
            {"key": "Todos", "label": "Todos", "count": len(cards)},
            {"key": "Roadmap", "label": "Roadmap", "count": count("Roadmap")},
            {"key": "Gemba", "label": "Gemba", "count": count("Gemba")},
            {"key": "Sugestão", "label": "Sugestões", "count": count("Sugestão")},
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


def transform_suggestion(suggestion_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    tenant_id = _tenant_id()
    row = _suggestion_or_404(tenant_id, suggestion_id)
    if row.status != "nova":
        raise ValueError("Esta sugestão já foi decidida.")
    title = str(payload.get("title") or row.text).strip()
    if not title:
        raise ValueError("O desafio precisa de um título.")
    kr_id = str(payload.get("kr_id") or "").strip() or None
    owner = str(payload.get("owner_name") or "").strip() or None
    author = db.session.get(User, row.user_id)
    when = row.created_at.strftime("%d/%m") if row.created_at else ""
    who = author.name if author else "alguém da equipe"
    domain = "geral"
    block_id = None
    if kr_id:
        kr = db.session.get(OkrKeyResult, uuid.UUID(kr_id))
        if kr is None or kr.tenant_id != tenant_id:
            raise ValueError("Resultado-chave inválido.")
        domain = kr.domain_key or domain
        block_id = str(kr.framework_block_id) if kr.framework_block_id else None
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
            "owner_name": owner or who,
            "from_text": f"Sugestão de {who}, pelo painel da DeXter{f' em {when}' if when else ''}.",
            "suggestion_id": str(row.id),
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
        raise ValueError("O desafio precisa de um título.")
    kr_id = str(payload.get("kr_id") or "").strip() or None
    owner = str(payload.get("owner_name") or "").strip() or None
    domain = "geral"
    block_id = None
    if kr_id:
        kr = db.session.get(OkrKeyResult, uuid.UUID(kr_id))
        if kr is None or kr.tenant_id != tenant_id:
            raise ValueError("Resultado-chave inválido.")
        domain = kr.domain_key or domain
        block_id = str(kr.framework_block_id) if kr.framework_block_id else None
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
        goals={"owner_name": owner} if owner else {},
    )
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
        raise ValueError("Desafio inválido.") from exc
    sprint = db.session.get(TdSprint, wanted)
    if sprint is None or sprint.tenant_id != tenant_id:
        raise ValueError("Desafio não encontrado.")
    return sprint


def assert_drag(kind: str, current: str, target: str) -> None:
    if kind == "suggestion" and target in {"execucao", "concluido"}:
        raise ValueError("Não dá para pular de Sugestões para Em execução.")
    if kind == "suggestion" and target != "planejado":
        raise ValueError("Essa passagem não é permitida.")
    if current == "sugestoes" and target == "execucao":
        raise ValueError("Não dá para pular de Sugestões para Em execução.")
    allowed = {
        ("planejado", "execucao"),
        ("execucao", "planejado"),
        ("execucao", "concluido"),
    }
    if (current, target) not in allowed:
        raise ValueError("Essa passagem não é permitida.")


def move_challenge(sprint_id: str, target: str, *, confirm: bool = False) -> dict[str, Any]:
    tenant_id = _tenant_id()
    sprint = _sprint_or_404(tenant_id, sprint_id)
    now = _now()
    current = _column(sprint, now)
    if current is None:
        raise ValueError("Este desafio não está no quadro.")
    allowed = {
        ("planejado", "execucao"),
        ("execucao", "planejado"),
        ("execucao", "concluido"),
    }
    if (current, target) not in allowed:
        if current == "sugestoes" and target == "execucao":
            raise ValueError("Não dá para pular de Sugestões para Em execução.")
        raise ValueError("Essa passagem não é permitida.")
    if target == "planejado" and not confirm:
        raise ValueError("Confirme para voltar o desafio a Planejado.")
    if target == "concluido" and not confirm:
        raise ValueError("Confirme para concluir o desafio.")
    stage = {
        "execucao": TdKanbanStage.EXECUCAO.value,
        "planejado": TdKanbanStage.PLANEJADA.value,
        "concluido": TdKanbanStage.CONCLUIDA.value,
    }[target]
    updated = TdService().update_sprint(str(sprint.id), {"kanban_stage": stage})
    return {"sprint": updated.to_dict()}


def start_challenge(sprint_id: str) -> dict[str, Any]:
    return move_challenge(sprint_id, "execucao", confirm=True)


def conclude_challenge(sprint_id: str) -> dict[str, Any]:
    return move_challenge(sprint_id, "concluido", confirm=True)
