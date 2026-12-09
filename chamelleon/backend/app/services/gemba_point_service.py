"""Pontos de Gemba (turma, e no futuro a frente) dentro de uma unidade operacional."""

from __future__ import annotations

import re
import unicodedata
import uuid
from datetime import date, timedelta
from typing import Any

from flask import g

from app.database.models import db
from app.models.kaizen_models import STAGE_CONCLUIDO, GembaPoint, KaizenTicket, Restriction
from app.models.operational_models import OperationalSite
from app.services.field_operations_profile_service import resolve_gemba_profile


def normalize_point_key(name: str) -> str:
    text = unicodedata.normalize("NFD", name or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text


def ensure_gemba_point(
    *,
    tenant_id: uuid.UUID,
    operational_site_id: uuid.UUID,
    kind: str,
    name: str,
    external_key: str | None = None,
) -> tuple[GembaPoint, bool]:
    """Devolve o ponto da unidade. A segunda chamada com a mesma chave não duplica."""
    key = (external_key or normalize_point_key(name)).strip()
    if not key:
        raise ValueError("Ponto de Gemba sem chave.")
    clean_name = (name or key).strip()[:255]
    existing = GembaPoint.query.filter_by(
        operational_site_id=operational_site_id,
        kind=kind,
        external_key=key,
    ).first()
    if existing:
        if clean_name and existing.name != clean_name:
            existing.name = clean_name
        if not existing.is_active:
            existing.is_active = True
        return existing, False

    point = GembaPoint(
        tenant_id=tenant_id,
        operational_site_id=operational_site_id,
        kind=kind[:32],
        name=clean_name,
        external_key=key[:255],
        is_active=True,
    )
    db.session.add(point)
    db.session.flush()
    return point, True


class GembaPointQueryService:
    def list_for_site(self, site_id: str) -> dict[str, Any]:
        site = self._site(site_id)
        profile = resolve_gemba_profile(site.industry_type)
        if not profile or profile.get("level") != "point":
            return {"gemba": profile, "points": []}

        since = date.today() - timedelta(days=7)
        points = (
            GembaPoint.query.filter_by(operational_site_id=site.id, is_active=True)
            .order_by(GembaPoint.name.asc())
            .all()
        )
        rows = []
        for point in points:
            occurrences = Restriction.query.filter(
                Restriction.gemba_point_id == point.id,
                Restriction.occurrence_date >= since,
            ).count()
            open_kaizen = (
                KaizenTicket.query.filter(
                    KaizenTicket.gemba_point_id == point.id,
                    KaizenTicket.workflow_stage != STAGE_CONCLUIDO,
                ).count()
                > 0
            )
            rows.append(
                {
                    **point.to_dict(),
                    "occurrences_7d": occurrences,
                    "open_kaizen": open_kaizen,
                }
            )
        return {"gemba": profile, "points": rows}

    @staticmethod
    def _site(site_id: str) -> OperationalSite:
        try:
            site_uuid = uuid.UUID(str(site_id).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError("Unidade operacional inválida.") from exc
        site = OperationalSite.query.filter_by(id=site_uuid, tenant_id=g.tenant_id).first()
        if not site:
            raise ValueError("Unidade operacional não encontrada.")
        return site
