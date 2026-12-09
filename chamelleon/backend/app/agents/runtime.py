"""Chama um agente e registra o uso. A falha do registro não derruba o recurso."""

from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar
from typing import Any

from flask import g, has_request_context
from sqlalchemy.orm import Session

from app.agents.registry import AGENT_BY_KEY
from app.database.models import db
from app.infrastructure.ai_client import invoke_claude_with_meta
from app.models.agent_models import AgentInvocation

logger = logging.getLogger(__name__)

_invocation_id: ContextVar[uuid.UUID | None] = ContextVar("agent_invocation_id", default=None)


def current_invocation_id() -> uuid.UUID | None:
    return _invocation_id.get()


def run_agent(
    agent_key: str,
    capability: str,
    *,
    tenant_id: uuid.UUID | str | None = None,
    user_id: uuid.UUID | str | None = None,
    **invoke_kwargs: Any,
) -> str:
    """Executa o modelo e grava uma linha. Em erro, grava e relança a exceção."""
    if agent_key not in AGENT_BY_KEY and agent_key != "builder":
        logger.warning("Agente desconhecido: %s.", agent_key)
    resolved_tenant = _as_uuid(tenant_id if tenant_id is not None else _from_g("tenant_id"))
    resolved_user = _as_uuid(user_id if user_id is not None else _from_g("user_id"))
    try:
        meta = invoke_claude_with_meta(**invoke_kwargs)
    except Exception:
        invocation = _insert(
            agent_key=agent_key,
            capability=capability,
            tenant_id=resolved_tenant,
            user_id=resolved_user,
            status="erro",
        )
        if invocation is not None:
            _invocation_id.set(invocation)
        raise
    invocation = _insert(
        agent_key=agent_key,
        capability=capability,
        tenant_id=resolved_tenant,
        user_id=resolved_user,
        status="ok",
        input_tokens=meta["input_tokens"],
        output_tokens=meta["output_tokens"],
        latency_ms=meta["latency_ms"],
        model_id=meta["model_id"],
    )
    if invocation is not None:
        _invocation_id.set(invocation)
    return meta["text"]


def mark_fallback(invocation_id: uuid.UUID | str | None = None) -> None:
    _update(invocation_id, status="fallback")


def record_outcome(invocation_id: uuid.UUID | str | None, outcome_ref: str | None) -> None:
    _update(invocation_id, outcome_ref=(str(outcome_ref)[:64] if outcome_ref else None))


def _update(
    invocation_id: uuid.UUID | str | None,
    *,
    status: str | None = None,
    outcome_ref: str | None = None,
) -> None:
    resolved = _as_uuid(invocation_id) or current_invocation_id()
    if resolved is None:
        return
    try:
        with Session(db.engine) as session:
            row = session.get(AgentInvocation, resolved)
            if row is None:
                return
            if status is not None:
                row.status = status
            if outcome_ref is not None:
                row.outcome_ref = outcome_ref
            session.commit()
    except Exception:
        logger.warning("Não foi possível atualizar o uso do agente %s.", resolved, exc_info=True)


def _insert(**fields: Any) -> uuid.UUID | None:
    try:
        row = AgentInvocation(
            agent_key=str(fields["agent_key"])[:32],
            capability=str(fields["capability"])[:48],
            tenant_id=fields.get("tenant_id"),
            user_id=fields.get("user_id"),
            status=fields.get("status") or "ok",
            input_tokens=fields.get("input_tokens"),
            output_tokens=fields.get("output_tokens"),
            latency_ms=fields.get("latency_ms"),
            model_id=(str(fields["model_id"])[:128] if fields.get("model_id") else None),
        )
        with Session(db.engine) as session:
            session.add(row)
            session.commit()
            return row.id
    except Exception:
        logger.warning(
            "Não foi possível registrar o uso do agente %s.",
            fields.get("agent_key"),
            exc_info=True,
        )
        return None


def _from_g(name: str) -> Any:
    try:
        if not has_request_context():
            return None
        return getattr(g, name, None)
    except Exception:
        return None


def _as_uuid(value: Any) -> uuid.UUID | None:
    if value is None or value == "":
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None
