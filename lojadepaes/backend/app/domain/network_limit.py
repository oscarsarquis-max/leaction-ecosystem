"""Limite por rede nas rotas públicas e no login."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.capacity import utc_now
from app.domain.errors import RateLimitError
from app.models.network import NetworkRateHit

FRIENDLY = "Muitas tentativas neste momento. Aguarde um pouco e tente de novo."


def assert_network_limit(
    session: Session,
    *,
    scope: str,
    client_host: str,
    limit: int,
    window: timedelta,
) -> None:
    host = (client_host or "unknown")[:80]
    since = utc_now() - window
    hits = session.scalar(
        select(func.count())
        .select_from(NetworkRateHit)
        .where(
            NetworkRateHit.scope == scope,
            NetworkRateHit.client_host == host,
            NetworkRateHit.created_at >= since,
        )
    )
    if int(hits or 0) >= limit:
        raise RateLimitError(FRIENDLY)
    session.add(NetworkRateHit(scope=scope, client_host=host))
    session.flush()
