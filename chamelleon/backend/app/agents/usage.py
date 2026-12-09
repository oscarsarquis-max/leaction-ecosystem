"""Agregações de uso dos agentes para o sysadmin. Sem leitura linha a linha."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import case, cast, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from app.agents.registry import AGENTS
from app.database.models import Framework, Tenant, TenantFramework, db
from app.models.agent_models import AgentInvocation
from app.models.td_models import TdSprint

UUID_TEXT = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"


def agents_usage(days: int = 30) -> dict[str, Any]:
    window = days if days in (7, 30, 90) else 30
    now = datetime.now(timezone.utc)
    since_window = now - timedelta(days=window)
    since_7 = now - timedelta(days=7)
    since_30 = now - timedelta(days=30)
    first = db.session.query(func.min(AgentInvocation.created_at)).scalar()

    weekly_keys = _iso_weeks(12)
    week_expr = func.to_char(AgentInvocation.created_at, 'IYYY"-W"IW')
    weekly_rows = (
        db.session.query(
            AgentInvocation.agent_key,
            week_expr,
            func.count(AgentInvocation.id),
        )
        .filter(AgentInvocation.created_at >= now - timedelta(weeks=12))
        .group_by(AgentInvocation.agent_key, week_expr)
        .all()
    )
    weekly_map: dict[tuple[str, str], int] = {
        (agent_key, week): int(calls) for agent_key, week, calls in weekly_rows
    }

    agents = []
    for agent in AGENTS:
        key = agent["key"]
        in_window = (
            AgentInvocation.agent_key == key,
            AgentInvocation.created_at >= since_window,
        )
        total, errors, fallbacks, avg_latency, input_tokens, output_tokens = (
            db.session.query(
                func.count(AgentInvocation.id),
                func.coalesce(
                    func.sum(case((AgentInvocation.status == "erro", 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(case((AgentInvocation.status == "fallback", 1), else_=0)),
                    0,
                ),
                func.avg(AgentInvocation.latency_ms),
                func.coalesce(func.sum(AgentInvocation.input_tokens), 0),
                func.coalesce(func.sum(AgentInvocation.output_tokens), 0),
            )
            .filter(*in_window)
            .one()
        )
        total = int(total or 0)
        agents.append(
            {
                "key": key,
                "name": agent["name"],
                "tagline": agent["tagline"],
                "layer": agent["layer"],
                "active": agent["active"],
                "companies_30d": _distinct(AgentInvocation.tenant_id, key, since_window),
                "users_7d": _distinct(AgentInvocation.user_id, key, since_7),
                "users_30d": _distinct(AgentInvocation.user_id, key, since_30),
                "calls": total,
                "weekly": [
                    {"week": week, "calls": weekly_map.get((key, week), 0)}
                    for week in weekly_keys
                ],
                "error_rate": round(int(errors or 0) / total, 4) if total else 0,
                "fallback_rate": round(int(fallbacks or 0) / total, 4) if total else 0,
                "avg_latency_ms": int(avg_latency) if avg_latency is not None else 0,
                "tokens": {"input": int(input_tokens or 0), "output": int(output_tokens or 0)},
                "outcomes": _outcomes(key, since_window),
            }
        )

    return {
        "since": first.date().isoformat() if first else None,
        "days": window,
        "agents": agents,
        "companies": _companies(),
    }


def _distinct(column: Any, agent_key: str, since: datetime) -> int:
    value = (
        db.session.query(func.count(func.distinct(column)))
        .filter(
            AgentInvocation.agent_key == agent_key,
            AgentInvocation.created_at >= since,
            column.isnot(None),
        )
        .scalar()
    )
    return int(value or 0)


def _outcomes(agent_key: str, since: datetime) -> dict[str, int]:
    if agent_key == "estrategico":
        return {
            "relatorios": _ok_count("estrategico", "relatorio", since),
            "planos": _ok_count("estrategico", "genese", since),
        }
    if agent_key == "tatico":
        return {
            "sprints_auditadas": _ok_count("tatico", "modulador", since),
            "sprints_concluidas": _concluded_sprints(since),
        }
    return {}


def _ok_count(agent_key: str, capability: str, since: datetime) -> int:
    value = (
        db.session.query(func.count(AgentInvocation.id))
        .filter(
            AgentInvocation.agent_key == agent_key,
            AgentInvocation.capability == capability,
            AgentInvocation.status == "ok",
            AgentInvocation.created_at >= since,
        )
        .scalar()
    )
    return int(value or 0)


def _concluded_sprints(since: datetime) -> int:
    value = (
        db.session.query(func.count(func.distinct(AgentInvocation.outcome_ref)))
        .join(
            TdSprint,
            TdSprint.id == cast(AgentInvocation.outcome_ref, PG_UUID(as_uuid=True)),
        )
        .filter(
            AgentInvocation.agent_key == "tatico",
            AgentInvocation.capability == "modulador",
            AgentInvocation.status == "ok",
            AgentInvocation.created_at >= since,
            AgentInvocation.outcome_ref.op("~")(UUID_TEXT),
            TdSprint.kanban_stage == "Concluida",
        )
        .scalar()
    )
    return int(value or 0)


def _companies() -> list[dict[str, Any]]:
    last_rows = (
        db.session.query(
            AgentInvocation.tenant_id,
            AgentInvocation.agent_key,
            func.max(AgentInvocation.created_at),
        )
        .filter(AgentInvocation.tenant_id.isnot(None))
        .group_by(AgentInvocation.tenant_id, AgentInvocation.agent_key)
        .all()
    )
    last_by_tenant: dict[uuid.UUID, dict[str, datetime | None]] = {}
    for tenant_id, agent_key, moment in last_rows:
        bucket = last_by_tenant.setdefault(tenant_id, {})
        bucket[agent_key] = moment

    industries = _industries()
    companies = []
    for tenant in Tenant.query.order_by(Tenant.name.asc()).all():
        moments = last_by_tenant.get(tenant.id, {})
        agents = {
            "estrategico": _iso(moments.get("estrategico")),
            "tatico": _iso(moments.get("tatico")),
            "dexter": _iso(moments.get("dexter")),
        }
        latest = max((moment for moment in moments.values() if moment), default=None)
        companies.append(
            {
                "tenant_id": str(tenant.id),
                "name": tenant.name,
                "industry": industries.get(tenant.id),
                "has_active_project": bool(tenant.has_active_project),
                "agents": agents,
                "_latest": latest,
            }
        )
    companies.sort(key=lambda row: row["_latest"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    for row in companies:
        row.pop("_latest", None)
    return companies


def _industries() -> dict[uuid.UUID, str | None]:
    rows = (
        db.session.query(
            TenantFramework.tenant_id,
            Framework.industry,
            TenantFramework.started_at,
        )
        .join(Framework, Framework.id == TenantFramework.framework_id)
        .filter(TenantFramework.status == "active")
        .all()
    )
    chosen: dict[uuid.UUID, tuple[datetime | None, str | None]] = {}
    for tenant_id, industry, started_at in rows:
        current = chosen.get(tenant_id)
        if current is None or (started_at or datetime.min.replace(tzinfo=timezone.utc)) >= (
            current[0] or datetime.min.replace(tzinfo=timezone.utc)
        ):
            chosen[tenant_id] = (started_at, industry)
    return {tenant_id: industry for tenant_id, (_, industry) in chosen.items()}


def _iso_weeks(count: int) -> list[str]:
    today = datetime.now(timezone.utc).date()
    monday = today - timedelta(days=today.weekday())
    weeks = []
    for offset in range(count - 1, -1, -1):
        day = monday - timedelta(weeks=offset)
        iso = day.isocalendar()
        weeks.append(f"{iso.year}-W{iso.week:02d}")
    return weeks


def _iso(moment: datetime | None) -> str | None:
    if moment is None:
        return None
    return moment.isoformat()
