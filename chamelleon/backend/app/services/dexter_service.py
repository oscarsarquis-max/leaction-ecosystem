"""Hoje na escola e sugestões ao DeXter. Sem conversa livre e sem análise automática."""

from __future__ import annotations

import uuid
from typing import Any

from app.database.models import Tenant, User, db
from app.models.dexter_models import SUGGESTION_STATUSES, DexterSuggestion
from app.services.cockpit_school import dexter_today_for_tenant

TEXT_MAX = 1000


def today_for_tenant(tenant_id: uuid.UUID) -> dict[str, Any]:
    """O tenant não guarda plano. `plan` fica nulo e o painel abre para todos."""
    return {
        "items": dexter_today_for_tenant(tenant_id),
        "plan": None,
    }


def create_suggestion(tenant_id: uuid.UUID, user_id: uuid.UUID, raw_text: Any) -> DexterSuggestion:
    text = raw_text.strip() if isinstance(raw_text, str) else ""
    if not text:
        raise ValueError("Escreva a sugestão.")
    if len(text) > TEXT_MAX:
        raise ValueError("A sugestão pode ter no máximo 1000 caracteres.")
    row = DexterSuggestion(
        tenant_id=tenant_id,
        user_id=user_id,
        text=text,
        status="nova",
    )
    db.session.add(row)
    db.session.commit()
    return row


def list_my_suggestions(tenant_id: uuid.UUID, user_id: uuid.UUID, limit: int = 20) -> list[dict[str, Any]]:
    rows = (
        DexterSuggestion.query.filter_by(tenant_id=tenant_id, user_id=user_id)
        .order_by(DexterSuggestion.created_at.desc())
        .limit(limit)
        .all()
    )
    return [row.to_dict() for row in rows]


def list_suggestions_by_company(limit: int = 100) -> list[dict[str, Any]]:
    rows = (
        db.session.query(DexterSuggestion, Tenant.name, User.name)
        .join(Tenant, Tenant.id == DexterSuggestion.tenant_id)
        .join(User, User.id == DexterSuggestion.user_id)
        .order_by(DexterSuggestion.created_at.desc())
        .limit(limit)
        .all()
    )
    grouped: dict[str, dict[str, Any]] = {}
    for suggestion, tenant_name, user_name in rows:
        key = str(suggestion.tenant_id)
        bucket = grouped.get(key)
        if bucket is None:
            bucket = {
                "tenant_id": key,
                "name": tenant_name,
                "suggestions": [],
            }
            grouped[key] = bucket
        if suggestion.status not in SUGGESTION_STATUSES:
            continue
        bucket["suggestions"].append(
            {
                "id": str(suggestion.id),
                "text": suggestion.text,
                "status": suggestion.status,
                "created_at": suggestion.created_at.isoformat() if suggestion.created_at else None,
                "author": user_name,
            }
        )
    return list(grouped.values())
