"""Visão consolidada do sysadmin — uma linha por empresa, histórico nas submissions."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import func

from app.database.models import (
    AssessmentItem,
    AssessmentResponse,
    AssessmentSubmission,
    Framework,
    Tenant,
    TenantFramework,
    TenantUser,
    db,
)
from app.models.td_models import (
    TD_ATIVIDADE_STATUSES,
    TD_KANBAN_STAGES,
    TdAtividade,
    TdAtividadeStatus,
    TdKanbanStage,
    TdSprint,
)
from app.services.diagnostic_completeness import completeness_summary


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _num(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def _choose_link(links: list[TenantFramework]) -> TenantFramework | None:
    """Só o vínculo ativo. Vínculo inativo não define o setor da empresa."""
    active = [link for link in links if link.status == "active"]
    if not active:
        return None
    return max(active, key=lambda link: link.started_at or datetime.min)


def load_tenant_framework_index() -> tuple[
    dict[Any, list[TenantFramework]], dict[str, Framework]
]:
    """Vínculos e catálogo usados pela visão de empresas. Só leitura."""
    links_by_tenant: dict[Any, list[TenantFramework]] = defaultdict(list)
    for link in TenantFramework.query.all():
        links_by_tenant[link.tenant_id].append(link)
    frameworks = {framework.id: framework for framework in Framework.query.all()}
    return links_by_tenant, frameworks


def chosen_framework(
    tenant_id: Any,
    links_by_tenant: dict[Any, list[TenantFramework]],
    frameworks: dict[str, Framework],
) -> tuple[TenantFramework | None, Framework | None]:
    """Mesma escolha de framework da visão de empresas, sem regravar vínculo."""
    link = _choose_link(links_by_tenant.get(tenant_id, []))
    framework = frameworks.get(link.framework_id) if link else None
    return link, framework


def _catalog(framework_id: str, cache: dict[str, list[AssessmentItem]]) -> list[AssessmentItem]:
    if framework_id not in cache:
        cache[framework_id] = AssessmentItem.query.filter_by(framework_id=framework_id).all()
    return cache[framework_id]


def _measure_progress(
    submission: AssessmentSubmission | None,
    framework_id: str,
    catalog_cache: dict[str, list[AssessmentItem]],
) -> dict[str, Any]:
    items = _catalog(framework_id, catalog_cache)
    if submission is None:
        return {
            "status": "not_started",
            "progress_pct": 0,
            "answered": 0,
            "total": len(items),
        }
    if submission.status == "completed":
        total = len(items)
        return {
            "status": "completed",
            "progress_pct": 100,
            "answered": total,
            "total": total,
        }

    responses = AssessmentResponse.query.filter_by(submission_id=submission.id).all()
    items_by_id = {item.id: item for item in items}
    summary = completeness_summary(items, responses, items_by_id)
    expected = summary.get("total_expected") or 0
    answered = summary.get("total_answered") or 0
    if expected <= 0:
        expected = len(items)
        answered = sum(1 for response in responses if _num(response.selected_value) is not None)
    pct = round((answered / expected) * 100, 1) if expected else 0
    return {
        "status": submission.status or "in_progress",
        "progress_pct": min(100, pct),
        "answered": answered,
        "total": expected,
    }


def _progress(
    link: TenantFramework | None,
    submissions: list[AssessmentSubmission],
    catalog_cache: dict[str, list[AssessmentItem]],
    frameworks: dict[str, Framework] | None = None,
) -> dict[str, Any]:
    if link is None:
        return {
            "status": "not_started",
            "progress_pct": 0,
            "answered": 0,
            "total": 0,
        }

    framework_subs = [sub for sub in submissions if sub.framework_id == link.framework_id]
    current_open = [sub for sub in framework_subs if sub.status == "in_progress"]
    other_open = [
        sub
        for sub in submissions
        if sub.status == "in_progress" and sub.framework_id != link.framework_id
    ]
    if other_open and not current_open:
        cycle = other_open[0]
        payload = _measure_progress(cycle, cycle.framework_id, catalog_cache)
        framework = (frameworks or {}).get(cycle.framework_id)
        payload["cycle_framework_name"] = framework.name if framework else cycle.framework_id
        return payload

    latest = framework_subs[-1] if framework_subs else None
    if latest is None:
        return _measure_progress(None, link.framework_id, catalog_cache)
    return _measure_progress(latest, link.framework_id, catalog_cache)


def _framework_sector(framework: Framework | None) -> str | None:
    if framework is None:
        return None
    metadata = framework.rules_metadata or {}
    sector = metadata.get("sector") or framework.industry
    if sector is None:
        return None
    text = str(sector).strip()
    return text or None


def _history_point(
    submission: AssessmentSubmission,
    frameworks: dict[str, Framework],
) -> dict[str, Any]:
    framework = frameworks.get(submission.framework_id)
    return {
        "submission_id": str(submission.id),
        "created_at": _iso(submission.created_at),
        "score_global": _num(submission.score_global),
        "pgen_pres": _num(submission.pgen_pres),
        "pgen_fut": _num(submission.pgen_fut),
        "pgen_gap": _num(submission.pgen_gap),
        "status": submission.status,
        "framework_id": submission.framework_id,
        "framework_name": framework.name if framework else None,
        "framework_sector": _framework_sector(framework),
    }


def _last_activity(*groups: list[datetime | None]) -> str | None:
    moments = [moment for group in groups for moment in group if moment is not None]
    if not moments:
        return None
    return _iso(max(moments))


def _count_by(items: list[Any], field: str, order: tuple[str, ...]) -> dict[str, int]:
    counts = {key: 0 for key in order}
    for item in items:
        key = getattr(item, field)
        counts[key] = counts.get(key, 0) + 1
    counts["total"] = len(items)
    return counts


def _execution_series(
    sprints: list[TdSprint],
    activities: list[TdAtividade],
) -> list[dict[str, Any]]:
    """Contagem acumulada. updated_at é o proxy da conclusão — não há log de transição."""
    events: list[tuple[datetime, str]] = []
    for sprint in sprints:
        if sprint.kanban_stage == TdKanbanStage.CONCLUIDA.value and sprint.updated_at:
            events.append((sprint.updated_at, "sprint"))
    for activity in activities:
        if activity.status == TdAtividadeStatus.CONCLUIDA.value and activity.updated_at:
            events.append((activity.updated_at, "activity"))
    events.sort(key=lambda item: item[0])

    series: list[dict[str, Any]] = []
    sprints_done = 0
    activities_done = 0
    for moment, kind in events:
        if kind == "sprint":
            sprints_done += 1
        else:
            activities_done += 1
        series.append(
            {
                "at": _iso(moment),
                "sprints_concluidas": sprints_done,
                "atividades_concluidas": activities_done,
            }
        )
    return series


def _roadmap(sprints: list[TdSprint], activities: list[TdAtividade]) -> dict[str, Any]:
    return {
        "started": bool(sprints),
        "sprints": _count_by(sprints, "kanban_stage", TD_KANBAN_STAGES),
        "activities": _count_by(activities, "status", TD_ATIVIDADE_STATUSES),
        "execution": _execution_series(sprints, activities),
    }


def list_companies_overview() -> list[dict[str, Any]]:
    """Uma empresa por tenant. O gráfico sai de assessment_submissions, sem tabela nova."""
    tenants = Tenant.query.order_by(Tenant.name.asc()).all()
    links_by_tenant, frameworks = load_tenant_framework_index()
    subs_by_tenant: dict[Any, list[AssessmentSubmission]] = defaultdict(list)
    for submission in AssessmentSubmission.query.order_by(AssessmentSubmission.created_at.asc()).all():
        subs_by_tenant[submission.tenant_id].append(submission)

    sprints_by_tenant: dict[Any, list[TdSprint]] = defaultdict(list)
    for sprint in TdSprint.query.all():
        sprints_by_tenant[sprint.tenant_id].append(sprint)
    activities_by_tenant: dict[Any, list[TdAtividade]] = defaultdict(list)
    for activity in TdAtividade.query.all():
        activities_by_tenant[activity.tenant_id].append(activity)

    user_counts = {
        row[0]: int(row[1])
        for row in db.session.query(TenantUser.tenant_id, func.count())
        .group_by(TenantUser.tenant_id)
        .all()
    }

    catalog_cache: dict[str, list[AssessmentItem]] = {}
    companies: list[dict[str, Any]] = []
    for tenant in tenants:
        link, framework = chosen_framework(tenant.id, links_by_tenant, frameworks)
        submissions = subs_by_tenant.get(tenant.id, [])
        sprints = sprints_by_tenant.get(tenant.id, [])
        activities = activities_by_tenant.get(tenant.id, [])
        companies.append(
            {
                "tenant_id": str(tenant.id),
                "name": tenant.name,
                "include_in_benchmark": bool(tenant.include_in_benchmark),
                "industry": framework.industry if framework else None,
                "framework_id": framework.id if framework else None,
                "framework_name": framework.name if framework else None,
                "framework_status": link.status if link else None,
                "framework_started_at": _iso(link.started_at) if link else None,
                "assessment": _progress(link, submissions, catalog_cache, frameworks),
                "users_count": user_counts.get(tenant.id, 0),
                "last_activity_at": _last_activity(
                    [
                        moment
                        for submission in submissions
                        for moment in (submission.evaluated_at, submission.created_at)
                    ],
                    [sprint.updated_at for sprint in sprints],
                    [activity.updated_at for activity in activities],
                ),
                "history": [
                    _history_point(submission, frameworks) for submission in submissions
                ],
                "roadmap": _roadmap(sprints, activities),
            }
        )
    return companies
