"""Portfólio Kaizen do sysadmin — uma linha por empresa, sem exigir empresa ativa."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import func

from app.database.models import Tenant, db
from app.models.kaizen_models import (
    KAIZEN_WORKFLOW_STAGES,
    SEVERITY_CRITICA,
    STAGE_ALERTA,
    STAGE_CINCO_PORQUES,
    STAGE_CONCLUIDO,
    KaizenTicket,
)
from app.services.sysadmin_overview_service import (
    chosen_framework,
    load_tenant_framework_index,
)

_OPEN_STAGES = tuple(stage for stage in KAIZEN_WORKFLOW_STAGES if stage != STAGE_CONCLUIDO)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _empty_stages() -> dict[str, int]:
    return {stage: 0 for stage in KAIZEN_WORKFLOW_STAGES}


def list_kaizen_portfolio() -> dict[str, Any]:
    """Contagem por empresa e fase. Empresa sem ticket entra com zeros."""
    stage_rows = (
        db.session.query(
            KaizenTicket.tenant_id,
            KaizenTicket.workflow_stage,
            func.count(),
            func.max(KaizenTicket.updated_at),
        )
        .group_by(KaizenTicket.tenant_id, KaizenTicket.workflow_stage)
        .all()
    )
    critical_rows = (
        db.session.query(KaizenTicket.tenant_id, func.count())
        .filter(
            KaizenTicket.workflow_stage == STAGE_ALERTA,
            KaizenTicket.severity == SEVERITY_CRITICA,
        )
        .group_by(KaizenTicket.tenant_id)
        .all()
    )

    counts: dict[Any, dict[str, int]] = defaultdict(_empty_stages)
    last_at: dict[Any, datetime] = {}
    for tenant_id, stage, count, updated in stage_rows:
        stage_key = str(stage or "")
        counts[tenant_id][stage_key] = int(count)
        if updated is not None and (tenant_id not in last_at or updated > last_at[tenant_id]):
            last_at[tenant_id] = updated

    critical = {tenant_id: int(count) for tenant_id, count in critical_rows}
    links_by_tenant, frameworks = load_tenant_framework_index()

    companies: list[dict[str, Any]] = []
    for tenant in Tenant.query.order_by(Tenant.name.asc()).all():
        _link, framework = chosen_framework(tenant.id, links_by_tenant, frameworks)
        stages = dict(counts.get(tenant.id) or _empty_stages())
        for stage in KAIZEN_WORKFLOW_STAGES:
            stages.setdefault(stage, 0)
        open_total = sum(int(stages.get(stage) or 0) for stage in _OPEN_STAGES)
        companies.append(
            {
                "tenant_id": str(tenant.id),
                "name": tenant.name,
                "industry": framework.industry if framework else None,
                "stages": stages,
                "open_total": open_total,
                "critical_alerts": critical.get(tenant.id, 0),
                "last_ticket_at": _iso(last_at.get(tenant.id)),
            }
        )

    def _sum(stage: str) -> int:
        return sum(int(company["stages"].get(stage) or 0) for company in companies)

    return {
        "companies": companies,
        "totals": {
            "open_total": sum(company["open_total"] for company in companies),
            STAGE_ALERTA: _sum(STAGE_ALERTA),
            STAGE_CINCO_PORQUES: _sum(STAGE_CINCO_PORQUES),
            STAGE_CONCLUIDO: _sum(STAGE_CONCLUIDO),
            "companies_with_alerts": sum(
                1 for company in companies if int(company["stages"].get(STAGE_ALERTA) or 0) > 0
            ),
        },
    }
