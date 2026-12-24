"""Cockpit da Transformação — leitura agregada da empresa ativa.

Números só existem quando há dado. Ausência vira None, nunca zero inventado.
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.core.sector_constants import DOMAIN_NAMES_PT, LEGACY_DOMAIN_ID_TO_KEY
from app.core.td_constants import ASSESSMENT_DOMAIN_TO_TD, TD_OFFICIAL_DOMAINS
from app.database.models import AssessmentSubmission, Framework, FrameworkDomain, db
from app.models.capacity_models import SprintSquad
from app.models.kaizen_models import (
    KAIZEN_WORKFLOW_STAGES,
    RESTRICTION_CATEGORY_LABELS,
    STAGE_CINCO_PORQUES,
    STAGE_CONCLUIDO,
    GembaPoint,
    KaizenTicket,
    Restriction,
)
from app.models.okr_models import OkrKeyResult
from app.models.operational_models import OperationalSite, WeeklyCommitment
from app.models.td_models import (
    TdAtividade,
    TdAtividadeStatus,
    TdKanbanStage,
    TdOriginType,
    TdSprint,
)
from app.services.sysadmin_overview_service import _history_point

_STAGE_LABEL = {
    TdKanbanStage.BACKLOG.value: "Em estruturação",
    TdKanbanStage.KAIZEN_ENTRADA.value: "Em estruturação",
    TdKanbanStage.PLANEJADA.value: "Planejado",
    TdKanbanStage.EXECUCAO.value: "Em execução",
}
_STAGE_RANK = {
    "Em execução": 0,
    "Planejado": 1,
    "Em estruturação": 2,
}
_DECISION_RANK = {
    "kaizen_decidir": 0,
    "sprint_sem_squad": 1,
    "sprint_parada": 2,
    "kr_desatualizado": 3,
    "gap_descoberto": 4,
}
_OPEN_KAIZEN = tuple(stage for stage in KAIZEN_WORKFLOW_STAGES if stage != STAGE_CONCLUIDO)


def build_cockpit(tenant_id) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    submissions = _completed_submissions(tenant_id)
    sprints = (
        TdSprint.query.filter(TdSprint.tenant_id == tenant_id)
        .order_by(TdSprint.updated_at.desc())
        .all()
    )
    sprint_ids = [sprint.id for sprint in sprints]
    activities = (
        TdAtividade.query.filter(TdAtividade.sprint_id.in_(sprint_ids)).all() if sprint_ids else []
    )
    squad_ids = (
        {
            row[0]
            for row in db.session.query(SprintSquad.sprint_id)
            .filter(SprintSquad.sprint_id.in_(sprint_ids))
            .all()
        }
        if sprint_ids
        else set()
    )
    key_results = (
        OkrKeyResult.query.filter(OkrKeyResult.tenant_id == tenant_id)
        .order_by(OkrKeyResult.created_at.asc())
        .all()
    )
    sites = OperationalSite.query.filter(
        OperationalSite.tenant_id == tenant_id,
        OperationalSite.is_active.is_(True),
    ).all()
    tickets = KaizenTicket.query.filter(KaizenTicket.tenant_id == tenant_id).all()

    gap_coverage = _gap_coverage(submissions[-1] if submissions else None, sprints)
    challenges, challenge_counts = _challenges(sprints, activities, squad_ids, key_results)
    maturity = _maturity(submissions)
    from app.services.cockpit_school import build_school_blocks

    school = build_school_blocks(
        tenant_id,
        today=now,
        latest=submissions[-1] if submissions else None,
        history=(maturity or {}).get("history"),
    )
    if maturity is not None:
        maturity["next_round_target"] = school["next_round_target"]
    for row in challenges:
        extra = school["challenge_extra"].get(row["id"], {})
        row["owner_name"] = extra.get("owner_name")
        row["kr_code"] = extra.get("kr_code")
        if extra.get("kr_text") and not row.get("kr"):
            row["kr"] = extra["kr_text"]
    gemba = _gemba(tenant_id, now.date(), sites)
    if gemba is not None:
        gemba.update(school["gemba_extra"])
    try:
        from app.services.sector_benchmark import attach_dimension_sectors

        attach_dimension_sectors(tenant_id, school["dimensions"])
    except Exception:
        logging.getLogger(__name__).exception("Falha ao montar a referência do setor no cockpit")
    return {
        "maturity": maturity,
        "levels": school["levels"],
        "dimensions": school["dimensions"],
        "matrix": school["matrix"],
        "dexter_today": school["dexter_today"],
        "kpis": school["kpis"],
        "team": school["team"],
        "education": school["education"],
        "decisions": _decisions(now, sprints, squad_ids, key_results, gap_coverage, tickets),
        "challenges": challenges,
        "challenge_counts": challenge_counts,
        "gap_coverage": gap_coverage,
        "key_results": _key_results(now, key_results, sprints, activities),
        "gemba": gemba,
    }


def _completed_submissions(tenant_id) -> list[AssessmentSubmission]:
    return (
        AssessmentSubmission.query.filter(
            AssessmentSubmission.tenant_id == tenant_id,
            AssessmentSubmission.status == "completed",
        )
        .order_by(AssessmentSubmission.created_at.asc(), AssessmentSubmission.id.asc())
        .all()
    )


def _num(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def _iso(moment: datetime | None) -> str | None:
    if moment is None:
        return None
    return moment.isoformat()


def _days_since(moment: datetime | None, now: datetime) -> int | None:
    if moment is None:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return max(0, (now - moment).days)


def _map_assessment_domain(raw: Any) -> str | None:
    """Chave de pdom_pres/pdom_fut → um dos 6 domínios TD.

    O cálculo PanelDX grava o id do domínio (ds, bm, … ou o id legado 1–9).
    Também aceita o nome oficial quando o snapshot já veio mapeado.
    """
    text = str(raw or "").strip()
    if not text:
        return None
    if text in TD_OFFICIAL_DOMAINS:
        return text
    mapped = ASSESSMENT_DOMAIN_TO_TD.get(text.lower())
    if mapped:
        return mapped
    if text.isdigit():
        canon = LEGACY_DOMAIN_ID_TO_KEY.get(int(text))
        if canon:
            return ASSESSMENT_DOMAIN_TO_TD.get(canon)
    return None


def _average_by_td(scores: dict[str, Any] | None) -> dict[str, float | None]:
    buckets: dict[str, list[float]] = defaultdict(list)
    for key, value in (scores or {}).items():
        domain = _map_assessment_domain(key)
        number = _num(value)
        if domain and number is not None:
            buckets[domain].append(number)
    averaged: dict[str, float | None] = {}
    for domain in TD_OFFICIAL_DOMAINS:
        values = buckets.get(domain) or []
        averaged[domain] = round(sum(values) / len(values), 2) if values else None
    return averaged


def _maturity(submissions: list[AssessmentSubmission]) -> dict[str, Any] | None:
    if not submissions:
        return None
    framework_ids = {submission.framework_id for submission in submissions}
    frameworks = {
        row.id: row for row in Framework.query.filter(Framework.id.in_(framework_ids)).all()
    }
    history = [_history_point(submission, frameworks) for submission in submissions]
    latest = submissions[-1]
    previous = submissions[-2] if len(submissions) > 1 else None
    first = submissions[0]
    latest_score = _num(latest.score_global)
    framework = frameworks.get(latest.framework_id)
    return {
        "score_global": latest_score,
        "maturity_level_name": latest.maturity_level_name,
        "pgen_fut": _num(latest.pgen_fut),
        "pgen_gap": _num(latest.pgen_gap),
        "framework_id": latest.framework_id,
        "framework_name": framework.name if framework else None,
        "created_at": _iso(latest.created_at),
        "delta_prev": _delta(latest_score, _num(previous.score_global) if previous else None),
        "delta_first": _delta(latest_score, _num(first.score_global) if previous else None),
        "history": history,
    }


def _delta(current: float | None, baseline: float | None) -> float | None:
    if current is None or baseline is None:
        return None
    return round(current - baseline, 2)


def _cause_filled(analysis: dict[str, Any] | None) -> bool:
    data = analysis or {}
    return bool(str(data.get("root_cause") or data.get("why_5") or "").strip())


def _control_pending(analysis: dict[str, Any] | None) -> bool:
    data = analysis or {}
    return data.get("within_local_control") is None


def _decisions(now, sprints, squad_ids, key_results, gap_coverage, tickets) -> list[dict[str, Any]]:
    ranked: list[tuple[int, int, dict[str, Any]]] = []
    for ticket in tickets:
        if ticket.workflow_stage != STAGE_CINCO_PORQUES:
            continue
        if not _cause_filled(ticket.root_cause_analysis) or not _control_pending(
            ticket.root_cause_analysis
        ):
            continue
        ranked.append(
            (
                _DECISION_RANK["kaizen_decidir"],
                _days_since(ticket.updated_at, now) or 0,
                {
                    "type": "kaizen_decidir",
                    "origin": "Gemba",
                    "why": "causa raiz sem decisão",
                    "title": ticket.title,
                    "action_label": "Decidir",
                    "href": f"/kaizen?ticket={ticket.id}",
                },
            )
        )
    for sprint in sprints:
        if sprint.kanban_stage == TdKanbanStage.PLANEJADA.value and sprint.id not in squad_ids:
            days = _days_since(sprint.updated_at, now) or 0
            ranked.append(
                (
                    _DECISION_RANK["sprint_sem_squad"],
                    days,
                    {
                        "type": "sprint_sem_squad",
                        "origin": "Diagnóstico",
                        "why": f"sem squad há {days} dias",
                        "title": sprint.title,
                        "action_label": "Formar squad",
                        "href": "/trajetoria",
                    },
                )
            )
        if sprint.kanban_stage == TdKanbanStage.EXECUCAO.value:
            days = _days_since(sprint.updated_at, now) or 0
            if days > 14:
                ranked.append(
                    (
                        _DECISION_RANK["sprint_parada"],
                        days,
                        {
                            "type": "sprint_parada",
                            "origin": "Diagnóstico",
                            "why": f"parada há {days} dias",
                            "title": sprint.title,
                            "action_label": "Destravar",
                            "href": "/trajetoria",
                        },
                    )
                )
    for kr in key_results:
        days = _days_since(kr.updated_at, now) or 0
        if days > 30:
            ranked.append(
                (
                    _DECISION_RANK["kr_desatualizado"],
                    days,
                    {
                        "type": "kr_desatualizado",
                        "origin": "Estratégia",
                        "why": f"sem atualização há {days} dias",
                        "title": kr.description,
                        "action_label": "Atualizar",
                        "href": "/strategic-planning",
                    },
                )
            )
    for domain in gap_coverage:
        if not domain["uncovered"]:
            continue
        gap = domain["gap"]
        gap_label = f"{gap:.2f}".replace(".", ",") if gap is not None else "—"
        ranked.append(
            (
                _DECISION_RANK["gap_descoberto"],
                int((gap or 0) * 100),
                {
                    "type": "gap_descoberto",
                    "origin": "Diagnóstico",
                    "why": f"gap {gap_label} sem desafio",
                    "title": domain["domain"],
                    "action_label": "Ver o plano",
                    "href": "/td/plan",
                },
            )
        )
    ranked.sort(key=lambda item: (item[0], -item[1]))
    return [item[2] for item in ranked[:6]]


def _origin_label(origin_type: str | None) -> str:
    if origin_type == TdOriginType.KAIZEN_EMERGENT.value:
        return "Gemba"
    if str(origin_type or "").strip().lower() == "dexter":
        return "DeXter"
    return "Diagnóstico"


def _challenges(sprints, activities, squad_ids, key_results):
    kr_by_id = {kr.id: kr.description for kr in key_results}
    done_by_sprint: dict = defaultdict(int)
    total_by_sprint: dict = defaultdict(int)
    for activity in activities:
        total_by_sprint[activity.sprint_id] += 1
        if activity.status == TdAtividadeStatus.CONCLUIDA.value:
            done_by_sprint[activity.sprint_id] += 1

    rows = []
    for sprint in sprints:
        if sprint.kanban_stage == TdKanbanStage.CONCLUIDA.value:
            continue
        stage = _STAGE_LABEL.get(sprint.kanban_stage, "Em estruturação")
        total = total_by_sprint[sprint.id]
        done = done_by_sprint[sprint.id]
        rows.append(
            {
                "id": str(sprint.id),
                "title": sprint.title,
                "origin": _origin_label(sprint.origin_type),
                "origin_type": sprint.origin_type,
                "domain": sprint.paneldx_domain,
                "stage": stage,
                "activities_done": done,
                "activities_total": total,
                "progress_pct": round(done / total * 100.0, 1) if total else None,
                "kr": kr_by_id.get(sprint.linked_kr_id),
                "has_squad": sprint.id in squad_ids,
                "suggestion": (
                    "Recomendada pela DeXter para começar"
                    if (sprint.goals_payload or {}).get("recomendada_onda1")
                    and sprint.kanban_stage == TdKanbanStage.PLANEJADA.value
                    else None
                ),
                "_updated_at": sprint.updated_at or sprint.created_at,
            }
        )
    rows.sort(key=lambda row: (_STAGE_RANK.get(row["stage"], 9), _sort_desc(row["_updated_at"])))
    counts = {"Diagnóstico": 0, "Gemba": 0}
    for row in rows:
        counts[row["origin"]] = counts.get(row["origin"], 0) + 1
    counts["total"] = len(rows)
    for row in rows:
        row.pop("_updated_at", None)
    return rows, counts


def _sort_desc(moment: datetime | None) -> float:
    if moment is None:
        return 0
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return -moment.timestamp()


def _active_by_domain(sprints) -> Counter:
    counts: Counter = Counter()
    for sprint in sprints:
        if sprint.kanban_stage == TdKanbanStage.CONCLUIDA.value:
            continue
        domain = _map_assessment_domain(sprint.paneldx_domain) or sprint.paneldx_domain
        counts[domain] += 1
    return counts


def _framework_domain_labels(framework_id: str | None) -> dict[str, str]:
    """Nome do domínio no framework da empresa, por chave (ds) e por id legado ('1')."""
    if not framework_id:
        return {}
    labels: dict[str, str] = {}
    rows = FrameworkDomain.query.filter_by(framework_id=framework_id).all()
    for row in rows:
        name = (row.name_doma or "").strip()
        if not name:
            continue
        if row.domain_key:
            labels[row.domain_key.strip().lower()] = name
        if row.legacy_id_doma is not None:
            labels[str(int(row.legacy_id_doma))] = name
    return labels


def _diagnostic_name(raw_key: Any, labels: dict[str, str]) -> str | None:
    text = str(raw_key or "").strip()
    if not text or text in TD_OFFICIAL_DOMAINS:
        return None
    if text in labels:
        return labels[text]
    lowered = text.lower()
    if lowered in labels:
        return labels[lowered]
    canon = LEGACY_DOMAIN_ID_TO_KEY.get(int(text)) if text.isdigit() else None
    if canon is None and lowered in LEGACY_DOMAIN_ID_TO_KEY.values():
        canon = lowered
    if canon and canon in labels:
        return labels[canon]
    if canon:
        return DOMAIN_NAMES_PT.get(canon)
    return None


def _sources_by_td(score_maps: list[dict[str, Any] | None], labels: dict[str, str]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = defaultdict(list)
    seen: dict[str, set[str]] = defaultdict(set)
    for scores in score_maps:
        for key in scores or {}:
            domain = _map_assessment_domain(key)
            if not domain:
                continue
            name = _diagnostic_name(key, labels) or str(key)
            if name in seen[domain]:
                continue
            seen[domain].add(name)
            found[domain].append(name)
    return found


def _gap_coverage(submission: AssessmentSubmission | None, sprints) -> list[dict[str, Any]]:
    present_raw = submission.pdom_pres if submission else None
    future_raw = submission.pdom_fut if submission else None
    labels = _framework_domain_labels(submission.framework_id if submission else None)
    present = _average_by_td(present_raw)
    ambition = _average_by_td(future_raw)
    sources = _sources_by_td([present_raw, future_raw], labels)
    active = _active_by_domain(sprints)
    rows = []
    for domain in TD_OFFICIAL_DOMAINS:
        pres = present[domain]
        fut = ambition[domain]
        gap = round(fut - pres, 2) if pres is not None and fut is not None else None
        active_count = int(active.get(domain, 0))
        source_names = sources.get(domain) or []
        # Sem domínio do diagnóstico por trás (hoje: Clientes) a linha só aparece
        # se já houver desafio ativo — e o frontend troca a barra pelo aviso.
        if not source_names and active_count == 0:
            continue
        rows.append(
            {
                "domain": domain,
                "present": pres,
                "ambition": fut,
                "gap": gap,
                "sources": source_names,
                "has_diagnostic": bool(source_names),
                "active_challenges": active_count,
                "uncovered": bool(gap is not None and gap >= 1.0 and active_count == 0),
            }
        )
    return rows


def _progress_pct(current: float | None, target: float | None) -> float | None:
    if target is None or target == 0:
        return None
    if current is None:
        return None
    raw = (current / target) * 100.0
    return round(min(100.0, max(0.0, raw)), 1)


def _key_results(now, key_results, sprints, activities) -> list[dict[str, Any]]:
    sprint_by_id = {sprint.id: sprint for sprint in sprints}
    linked: dict = defaultdict(list)
    seen: dict = defaultdict(set)
    for sprint in sprints:
        if sprint.kanban_stage == TdKanbanStage.CONCLUIDA.value:
            continue
        if sprint.linked_kr_id and sprint.id not in seen[sprint.linked_kr_id]:
            seen[sprint.linked_kr_id].add(sprint.id)
            linked[sprint.linked_kr_id].append({"id": str(sprint.id), "title": sprint.title})
    for activity in activities:
        sprint = sprint_by_id.get(activity.sprint_id)
        if sprint is None or sprint.kanban_stage == TdKanbanStage.CONCLUIDA.value:
            continue
        if activity.sprint_id in seen[activity.key_result_id]:
            continue
        seen[activity.key_result_id].add(activity.sprint_id)
        linked[activity.key_result_id].append({"id": str(sprint.id), "title": sprint.title})

    rows = []
    for kr in key_results:
        rows.append(
            {
                "description": kr.description,
                "current_value": _num(kr.current_value),
                "target_value": _num(kr.target_value),
                "metric_unit": kr.metric_unit,
                "progress_pct": _progress_pct(_num(kr.current_value), _num(kr.target_value)),
                "days_since_update": _days_since(kr.updated_at, now),
                "challenges": linked.get(kr.id, []),
            }
        )
    rows.sort(key=lambda row: (row["progress_pct"] is None, row["progress_pct"] or 0))
    return rows


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _gemba(tenant_id, today: date, sites: list[OperationalSite]) -> dict[str, Any] | None:
    profiles = []
    for site in sites:
        from app.services.field_operations_profile_service import gemba_for_site

        profile = gemba_for_site(site)
        if profile:
            profiles.append((site, profile))
    if not profiles:
        return None
    from app.services.inove_inbound_service import last_sync_at

    labels = _gemba_labels(profiles)
    moments = [
        last_sync_at(site.inove_instituicao_id)
        for site, _profile in profiles
        if site.inove_instituicao_id
    ]
    moments = [moment for moment in moments if moment]
    return {
        "labels": labels,
        "ppc_weekly": _ppc_weekly(tenant_id, today),
        "inove_last_sync_at": max(moments) if moments else None,
        "kaizen_open_by_stage": _kaizen_open(tenant_id),
        "hotspots": _hotspots(tenant_id, today, profiles),
    }


def _gemba_labels(profiles) -> dict[str, Any]:
    point_profiles = [profile for _, profile in profiles if profile.get("level") == "point"]
    chosen = point_profiles[0] if point_profiles and len(point_profiles) == len(profiles) else profiles[0][1]
    if point_profiles and len(point_profiles) == len(profiles):
        attention = chosen.get("point_label_plural") or "Pontos"
    elif not point_profiles:
        attention = _pluralize(chosen.get("site_label") or "Unidades")
    else:
        attention = "Lugares"
    return {
        "site_label": chosen.get("site_label"),
        "point_label": chosen.get("point_label"),
        "point_label_plural": chosen.get("point_label_plural"),
        "attention_label": attention,
        "level": chosen.get("level"),
    }


def _pluralize(label: str) -> str:
    text = (label or "").strip()
    if not text:
        return "Unidades"
    if text.endswith("s"):
        return text
    return f"{text}s"


def _ppc_weekly(tenant_id, today: date) -> list[dict[str, Any]]:
    from app.services.inove_school_sync import school_is_linked

    if school_is_linked(tenant_id):
        return _ppc_from_inove(tenant_id, today)
    start = _week_start(today) - timedelta(weeks=7)
    end = _week_start(today) + timedelta(days=6)
    rows = WeeklyCommitment.query.filter(
        WeeklyCommitment.tenant_id == tenant_id,
        WeeklyCommitment.commitment_date >= start,
        WeeklyCommitment.commitment_date <= end,
    ).all()
    by_week: dict[date, list[WeeklyCommitment]] = defaultdict(list)
    for row in rows:
        by_week[_week_start(row.commitment_date)].append(row)
    series = []
    for offset in range(8):
        week = start + timedelta(weeks=offset)
        bucket = by_week.get(week, [])
        evaluated = [item for item in bucket if item.is_completed is not None]
        fulfilled = sum(1 for item in evaluated if item.is_completed)
        series.append(
            {
                "week_start": week.isoformat(),
                "iso_week": week.isocalendar()[1],
                "fulfilled": fulfilled if evaluated else None,
                "evaluated": len(evaluated) if evaluated else None,
                "pct": round(100.0 * fulfilled / len(evaluated), 1) if evaluated else None,
            }
        )
    return series


def _ppc_from_inove(tenant_id, today: date) -> list[dict[str, Any]]:
    from app.models.inove_sync_models import GembaWeeklyLesson

    start = _week_start(today) - timedelta(weeks=7)
    end = _week_start(today)
    rows = GembaWeeklyLesson.query.filter(
        GembaWeeklyLesson.tenant_id == tenant_id,
        GembaWeeklyLesson.week_start >= start,
        GembaWeeklyLesson.week_start <= end,
    ).all()
    by_week: dict[date, dict[str, int]] = defaultdict(lambda: {"planned": 0, "given": 0})
    for row in rows:
        bucket = by_week[row.week_start]
        bucket["planned"] += int(row.planned or 0)
        bucket["given"] += int(row.given or 0)
    series = []
    for offset in range(8):
        week = start + timedelta(weeks=offset)
        bucket = by_week.get(week, {"planned": 0, "given": 0})
        planned = bucket["planned"]
        given = bucket["given"]
        series.append(
            {
                "week_start": week.isoformat(),
                "iso_week": week.isocalendar()[1],
                "fulfilled": given if planned else None,
                "evaluated": planned if planned else None,
                "pct": round(100.0 * given / planned, 1) if planned else None,
            }
        )
    return series


def _kaizen_open(tenant_id) -> dict[str, int]:
    counts = {stage: 0 for stage in _OPEN_KAIZEN}
    rows = (
        db.session.query(KaizenTicket.workflow_stage, db.func.count(KaizenTicket.id))
        .filter(
            KaizenTicket.tenant_id == tenant_id,
            KaizenTicket.workflow_stage.in_(_OPEN_KAIZEN),
        )
        .group_by(KaizenTicket.workflow_stage)
        .all()
    )
    for stage, count in rows:
        counts[stage] = int(count)
    return counts


def _hotspots(tenant_id, today: date, profiles) -> list[dict[str, Any]]:
    site_level = {site.id: profile.get("level") for site, profile in profiles}
    site_name = {site.id: site.name for site, _ in profiles}
    since = today - timedelta(days=7)
    restrictions = Restriction.query.filter(
        Restriction.tenant_id == tenant_id,
        Restriction.occurrence_date >= since,
        Restriction.occurrence_date <= today,
    ).all()
    point_ids = {row.gemba_point_id for row in restrictions if row.gemba_point_id}
    points = {
        point.id: point
        for point in GembaPoint.query.filter(GembaPoint.id.in_(point_ids)).all()
    } if point_ids else {}

    groups: dict[tuple, list[Restriction]] = defaultdict(list)
    for row in restrictions:
        level = site_level.get(row.operational_site_id)
        if level == "point":
            if not row.gemba_point_id:
                continue
            groups[("point", row.gemba_point_id)].append(row)
        elif level == "site":
            if not row.operational_site_id:
                continue
            groups[("site", row.operational_site_id)].append(row)

    ranked = sorted(groups.items(), key=lambda item: len(item[1]), reverse=True)[:3]
    hotspots = []
    for (kind, entity_id), rows in ranked:
        categories = Counter(row.category for row in rows)
        category, _ = categories.most_common(1)[0]
        if kind == "point":
            point = points.get(entity_id)
            name = point.name if point else "Ponto"
        else:
            name = site_name.get(entity_id) or "Unidade"
        hotspots.append(
            {
                "name": name,
                "count": len(rows),
                "category": RESTRICTION_CATEGORY_LABELS.get(category, category),
            }
        )
    return hotspots
