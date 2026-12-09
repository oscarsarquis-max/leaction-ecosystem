"""Período do ritmo dos resultados-chave. O padrão depende do setor; o gestor pode gravar outro."""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any


def default_bounds(education: bool, today: date) -> tuple[date, date]:
    """Educação: 1º de fevereiro a 15 de dezembro. Demais setores: ano civil."""
    year = today.year
    if education:
        return date(year, 2, 1), date(year, 12, 15)
    return date(year, 1, 1), date(year, 12, 31)


def expectation(start: date, end: date, today: date) -> dict[str, Any]:
    """Fração do período já decorrida e a semana corrente."""
    if end < start:
        start, end = end, start
    span = (end - start).days
    weeks = max(1, math.ceil(span / 7)) if span else 1
    if today < start:
        return {
            "expected_pct": 0.0,
            "week": 0,
            "weeks": weeks,
            "before_start": True,
        }
    if today >= end or span == 0:
        return {
            "expected_pct": 100.0,
            "week": weeks,
            "weeks": weeks,
            "before_start": False,
        }
    elapsed = (today - start).days
    return {
        "expected_pct": round(elapsed / span * 100.0, 1),
        "week": min(weeks, elapsed // 7 + 1),
        "weeks": weeks,
        "before_start": False,
    }


def calendar_status(
    progress: float | None,
    expected_pct: float,
    *,
    before_start: bool,
) -> str | None:
    """No ritmo, atenção ou risco em relação ao que o calendário já pedia."""
    if before_start:
        return "Não começou"
    if progress is None:
        return None
    if progress >= expected_pct - 5:
        return "No ritmo"
    if progress >= expected_pct - 20:
        return "Atenção"
    return "Em risco"


def _parse_day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _saved_bounds(tenant) -> tuple[date, date] | None:
    raw = ((tenant.settings or {}) if tenant is not None else {}).get("okr_period") or {}
    start = _parse_day(raw.get("start"))
    end = _parse_day(raw.get("end"))
    if start is None or end is None:
        return None
    return start, end


def period_snapshot(tenant, today: date) -> dict[str, Any]:
    from app.services.okr_framework_matrix import tenant_uses_education_matrix

    education = bool(tenant is not None and tenant_uses_education_matrix(tenant.id))
    saved = _saved_bounds(tenant)
    if saved:
        start, end = saved
        source = "saved"
    else:
        start, end = default_bounds(education, today)
        source = "default"
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "source": source,
        "education": education,
        **expectation(start, end, today),
    }


def save_okr_period(tenant, start: date, end: date) -> None:
    settings = dict(tenant.settings or {})
    settings["okr_period"] = {"start": start.isoformat(), "end": end.isoformat()}
    tenant.settings = settings
