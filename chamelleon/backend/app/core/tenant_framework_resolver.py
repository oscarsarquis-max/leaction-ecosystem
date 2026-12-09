"""Resolve o framework ativo de um tenant, sem trocar o setor da empresa."""

from __future__ import annotations

import logging
import uuid

from app.core.rbac.constants import ROLE_LED
from app.database.models import Framework, TenantFramework, TenantUser, db
from app.infrastructure.web_search import normalize_sector_name

logger = logging.getLogger(__name__)


def _active_framework_link(tenant_id: uuid.UUID) -> TenantFramework | None:
    return (
        TenantFramework.query.filter_by(tenant_id=tenant_id, status="active")
        .order_by(TenantFramework.started_at.desc())
        .first()
    )


def _framework_from_link(link: TenantFramework | None) -> Framework | None:
    if not link:
        return None
    framework = db.session.get(Framework, link.framework_id)
    if framework and framework.is_active:
        return framework
    return None


def _ensure_tenant_framework_link(tenant_id: uuid.UUID, framework_id: str) -> Framework | None:
    framework = db.session.get(Framework, framework_id)
    if not framework or not framework.is_active:
        return None

    existing = _active_framework_link(tenant_id)
    if existing and existing.framework_id == framework_id:
        return framework

    if existing:
        existing.status = "inactive"

    db.session.add(
        TenantFramework(
            tenant_id=tenant_id,
            framework_id=framework_id,
            status="active",
        )
    )
    db.session.commit()
    logger.info("Tenant %s vinculado ao framework %s.", tenant_id, framework_id)
    return framework


def _sector_key(framework: Framework | None) -> str:
    if framework is None:
        return ""
    metadata = framework.rules_metadata or {}
    raw = framework.industry or metadata.get("sector") or ""
    return normalize_sector_name(str(raw))


def _recency_key(framework: Framework) -> tuple[str, str]:
    """Framework não tem created_at. Usa a data de publicação no metadata, se houver."""
    metadata = framework.rules_metadata or {}
    stamp = ""
    for key in ("published_at", "created_at", "updated_at"):
        raw = metadata.get(key)
        if raw:
            stamp = str(raw)
            break
    return (stamp, framework.id)


def resolve_framework_for_tenant(tenant_id: uuid.UUID) -> Framework | None:
    """Devolve o framework ativo do mesmo setor. Nunca troca a empresa de setor."""
    link = _active_framework_link(tenant_id)
    framework = _framework_from_link(link)
    if framework:
        return framework
    if link is None:
        return None

    stale = db.session.get(Framework, link.framework_id)
    sector = _sector_key(stale)
    candidates = [
        row
        for row in Framework.query.filter_by(is_active=True).all()
        if sector and _sector_key(row) == sector
    ]
    if not candidates:
        logger.error("Tenant %s sem framework ativo do setor %s", tenant_id, sector)
        return None

    if len(candidates) > 1:
        logger.warning(
            "Tenant %s tem mais de um framework ativo do setor %s: %s",
            tenant_id,
            sector,
            [row.id for row in candidates],
        )
    chosen = max(candidates, key=_recency_key)
    return _ensure_tenant_framework_link(tenant_id, chosen.id)


def relink_orphan_lead_tenants(framework_id: str, sector: str) -> int:
    """Re-vincula leads órfãos do mesmo setor do catálogo publicado.

    Empresa sem vínculo fica como está. Empresa de outro setor também.
    """
    framework = db.session.get(Framework, framework_id)
    if not framework or not framework.is_active:
        return 0

    published_sector = _sector_key(framework)
    sector_norm = normalize_sector_name(sector)
    if not published_sector or (sector_norm and published_sector != sector_norm):
        return 0

    linked = 0
    seen_tenants: set[uuid.UUID] = set()

    for membership in TenantUser.query.filter_by(role=ROLE_LED).all():
        tenant_id = membership.tenant_id
        if tenant_id in seen_tenants:
            continue
        seen_tenants.add(tenant_id)

        link = _active_framework_link(tenant_id)
        if _framework_from_link(link):
            continue
        if link is None:
            logger.warning("Tenant %s sem vínculo; a publicação não re-vincula.", tenant_id)
            continue

        stale = db.session.get(Framework, link.framework_id)
        if _sector_key(stale) != published_sector:
            continue

        _ensure_tenant_framework_link(tenant_id, framework_id)
        linked += 1

    return linked
