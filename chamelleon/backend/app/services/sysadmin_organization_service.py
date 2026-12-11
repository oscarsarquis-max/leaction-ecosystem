"""Cadastro consolidado do sysadmin — empresas e unidades, sem exigir empresa ativa."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func

from app.core.rbac.constants import ROLE_LED
from app.database.models import Tenant, TenantUser, User, db
from app.models.operational_models import OperationalSite
from app.models.organization_models import OrganizationalUnit
from app.services.client_journey_service import ORG_PROFILE_KEY
from app.services.sysadmin_overview_service import (
    chosen_framework,
    load_tenant_framework_index,
)

_UNIT_TYPE_ORDER = {
    "Matriz": 0,
    "Filial": 1,
    "Escritorio": 2,
    "Deposito": 3,
    "Outro": 4,
}


def _employee_count(tenant: Tenant) -> int | None:
    profile = (tenant.context_data or {}).get(ORG_PROFILE_KEY) or {}
    if not isinstance(profile, dict):
        return None
    raw = profile.get("employee_count")
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _address(tenant: Tenant) -> str | None:
    profile = (tenant.context_data or {}).get(ORG_PROFILE_KEY) or {}
    if not isinstance(profile, dict):
        return None
    raw = profile.get("address")
    if raw is None:
        return None
    text = str(raw).strip()
    return text or None


def _company_payload(
    tenant: Tenant,
    *,
    industry: str | None,
    framework_name: str | None,
    org_units_total: int,
    operational_sites_total: int,
    leaders: list[str],
) -> dict[str, Any]:
    return {
        "tenant_id": str(tenant.id),
        "name": tenant.name,
        "industry": industry,
        "framework_name": framework_name,
        "document": tenant.document,
        "employee_count": _employee_count(tenant),
        "has_active_project": bool(tenant.has_active_project),
        "org_units_total": org_units_total,
        "operational_sites_total": operational_sites_total,
        "leaders": leaders,
    }


def _counts_by_tenant() -> tuple[dict[Any, int], dict[Any, int], dict[Any, list[str]]]:
    unit_rows = (
        db.session.query(OrganizationalUnit.tenant_id, func.count())
        .filter(OrganizationalUnit.is_active.is_(True))
        .group_by(OrganizationalUnit.tenant_id)
        .all()
    )
    site_rows = (
        db.session.query(OperationalSite.tenant_id, func.count())
        .filter(OperationalSite.is_active.is_(True))
        .group_by(OperationalSite.tenant_id)
        .all()
    )
    leader_rows = (
        db.session.query(TenantUser.tenant_id, User.name)
        .join(User, User.id == TenantUser.user_id)
        .filter(TenantUser.role == ROLE_LED)
        .order_by(User.name.asc())
        .all()
    )
    units = {tenant_id: int(count) for tenant_id, count in unit_rows}
    sites = {tenant_id: int(count) for tenant_id, count in site_rows}
    leaders: dict[Any, list[str]] = {}
    for tenant_id, name in leader_rows:
        leaders.setdefault(tenant_id, []).append(name)
    return units, sites, leaders


def list_organization_portfolio() -> dict[str, Any]:
    """Uma linha por empresa. Contagens só de unidades e locais ativos."""
    unit_counts, site_counts, leaders = _counts_by_tenant()
    links_by_tenant, frameworks = load_tenant_framework_index()
    companies = []
    declared = 0
    missing_employees = 0
    for tenant in Tenant.query.order_by(Tenant.name.asc()).all():
        _link, framework = chosen_framework(tenant.id, links_by_tenant, frameworks)
        row = _company_payload(
            tenant,
            industry=framework.industry if framework else None,
            framework_name=framework.name if framework else None,
            org_units_total=unit_counts.get(tenant.id, 0),
            operational_sites_total=site_counts.get(tenant.id, 0),
            leaders=leaders.get(tenant.id, []),
        )
        companies.append(row)
        if row["employee_count"] is None:
            missing_employees += 1
        else:
            declared += row["employee_count"]
    return {
        "companies": companies,
        "totals": {
            "companies": len(companies),
            "org_units": sum(row["org_units_total"] for row in companies),
            "employee_count_declared": declared,
            "companies_without_employee_count": missing_employees,
        },
    }


def get_organization_portfolio_detail(tenant_id: str) -> dict[str, Any] | None:
    """Cadastro e unidades ativas de uma empresa. None se o id não existir."""
    try:
        parsed = uuid.UUID(str(tenant_id))
    except (TypeError, ValueError):
        return None
    tenant = db.session.get(Tenant, parsed)
    if tenant is None:
        return None

    unit_counts, site_counts, leaders = _counts_by_tenant()
    links_by_tenant, frameworks = load_tenant_framework_index()
    _link, framework = chosen_framework(tenant.id, links_by_tenant, frameworks)
    payload = _company_payload(
        tenant,
        industry=framework.industry if framework else None,
        framework_name=framework.name if framework else None,
        org_units_total=unit_counts.get(tenant.id, 0),
        operational_sites_total=site_counts.get(tenant.id, 0),
        leaders=leaders.get(tenant.id, []),
    )

    site_rows = (
        db.session.query(OperationalSite.organizational_unit_id, func.count())
        .filter(
            OperationalSite.tenant_id == tenant.id,
            OperationalSite.is_active.is_(True),
            OperationalSite.organizational_unit_id.isnot(None),
        )
        .group_by(OperationalSite.organizational_unit_id)
        .all()
    )
    sites_by_unit = {unit_id: int(count) for unit_id, count in site_rows}
    units = (
        OrganizationalUnit.query.filter_by(tenant_id=tenant.id, is_active=True)
        .all()
    )
    units.sort(key=lambda unit: (_UNIT_TYPE_ORDER.get(unit.unit_type, 9), (unit.name or "").casefold()))
    from app.services.inove_inbound_service import last_sync_at

    schools = (
        OperationalSite.query.filter_by(tenant_id=tenant.id, is_active=True)
        .order_by(OperationalSite.name.asc())
        .all()
    )
    from app.services.field_operations_profile_service import gemba_for_tenant

    payload["gemba"] = gemba_for_tenant(tenant.id)
    payload["schools"] = [
        {
            "id": str(site.id),
            "name": site.name,
            "industry_type": site.industry_type,
            "inove_instituicao_id": site.inove_instituicao_id,
            "inove_last_sync_at": last_sync_at(site.inove_instituicao_id),
        }
        for site in schools
    ]
    payload["address"] = _address(tenant)
    payload["units"] = [
        {
            "id": str(unit.id),
            "name": unit.name,
            "unit_type": unit.unit_type,
            "address": unit.address,
            "responsible_name": unit.responsible_name,
            "responsible_email": unit.responsible_email,
            "operational_sites_total": sites_by_unit.get(unit.id, 0),
        }
        for unit in units
    ]
    return payload


def connect_school_to_inove(site_id: str, instituicao_id: Any) -> dict[str, Any] | None:
    """Grava o id da instituição. Vazio desliga a ponte; o histórico permanece."""
    try:
        parsed = uuid.UUID(str(site_id))
    except (TypeError, ValueError):
        return None
    site = db.session.get(OperationalSite, parsed)
    if site is None:
        return None
    from app.services.field_operations_profile_service import assert_inove_allowed

    text = str(instituicao_id or "").strip()
    if text:
        assert_inove_allowed(site)
    if len(text) > 64:
        raise ValueError("Identificador da instituição inove4us é longo demais.")
    site.inove_instituicao_id = text or None
    db.session.commit()
    if site.inove_instituicao_id:
        from app.services.inove_inbound_service import process_institution

        process_institution(site.inove_instituicao_id)
    from app.services.inove_inbound_service import last_sync_at

    return {
        "id": str(site.id),
        "name": site.name,
        "industry_type": site.industry_type,
        "inove_instituicao_id": site.inove_instituicao_id,
        "inove_last_sync_at": last_sync_at(site.inove_instituicao_id),
    }
