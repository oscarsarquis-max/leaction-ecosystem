"""Painel de objetivos e resultados-chave, com cobertura do framework."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy.orm import joinedload

from app.database.models import (
    FrameworkBlock,
    FrameworkDimension,
    FrameworkDomain,
    db,
)
from app.models.okr_models import OkrCheckin, OkrDriver, OkrKeyResult
from app.models.td_models import TdAtividade, TdSprint
from app.services.okr_framework_matrix import (
    DIMENSION_ORDER,
    DOMAIN_ORDER,
    FALLBACK_DIMENSION_NAMES,
    dimension_display_name,
    sector_dimension_key,
)
from app.services.okr_maturity import (
    _dimension_score,
    cell_scores_for_submission,
    latest_completed_submission,
)

AUTOMATIC_SOURCES = frozenset({"diagnostico", "inove4us", "kaizen"})
SOON_SOURCES = frozenset({"inove4us", "kaizen"})
ACTIVITY_STATUSES = ("Backlog", "Em_Andamento", "Concluida", "Bloqueada")

ORIGIN_LABELS = {
    "baseline": "Diagnóstico",
    "kaizen_emergent": "Gemba",
}
STAGE_LABELS = {
    "Backlog": "Backlog",
    "Kaizen_Entrada": "Entrada Kaizen",
    "Planejada": "Planejada",
    "Execucao": "Em execução",
    "Concluida": "Concluída",
}


def _pace_pct(current: float | None, start: float | None, target: float | None) -> float | None:
    if current is None or start is None or target is None:
        return None
    span = float(target) - float(start)
    if span == 0:
        return None
    return round((float(current) - float(start)) / span * 100.0, 1)


def _scale_pct(value: float | None, scale: float = 5.0) -> float:
    if value is None or scale == 0:
        return 0.0
    return round(max(0.0, min(100.0, float(value) / scale * 100.0)), 1)


def _priority(pres: float | None, urgency: float | None) -> float | None:
    if pres is None or urgency is None:
        return None
    return round(max(0.0, 4.0 - float(pres)) * float(urgency) / 2.0, 2)


def _first_deliverable_name(block: FrameworkBlock) -> str | None:
    deliverables = list(block.deliverables or [])
    if not deliverables:
        return None
    deliverables.sort(key=lambda row: ((row.legacy_id_derv is None), row.legacy_id_derv or 0, row.name_derv))
    return deliverables[0].name_derv


def _block_payload(block: FrameworkBlock | None) -> dict[str, Any] | None:
    if block is None:
        return None
    return {
        "id": str(block.id),
        "name": block.name_bloc,
        "first_deliverable": _first_deliverable_name(block),
    }


def _framework_maps(framework_id: str | None) -> dict[str, Any]:
    empty = {
        "dimensions": {},
        "domains": {},
        "blocks_by_cell": {},
        "blocks_by_id": {},
        "blocks_total": 0,
    }
    if not framework_id:
        return empty
    dimensions = {
        row.dimension_key: row
        for row in FrameworkDimension.query.filter_by(framework_id=framework_id).all()
        if row.dimension_key
    }
    domains = {
        (row.domain_key or "").lower(): row
        for row in FrameworkDomain.query.filter_by(framework_id=framework_id).all()
        if row.domain_key
    }
    blocks = (
        FrameworkBlock.query.filter_by(framework_id=framework_id)
        .options(
            joinedload(FrameworkBlock.dimension),
            joinedload(FrameworkBlock.domain),
            joinedload(FrameworkBlock.deliverables),
        )
        .all()
    )
    by_cell: dict[tuple[str, str], list[FrameworkBlock]] = {}
    by_id: dict[str, FrameworkBlock] = {}
    for block in blocks:
        by_id[str(block.id)] = block
        dim_key = block.dimension.dimension_key if block.dimension else None
        dom_key = (block.domain.domain_key or "").lower() if block.domain else None
        if dim_key and dom_key:
            by_cell.setdefault((dim_key, dom_key), []).append(block)
    for group in by_cell.values():
        group.sort(key=lambda row: ((row.legacy_id_bloc is None), row.legacy_id_bloc or 0, row.name_bloc))
    return {
        "dimensions": dimensions,
        "domains": domains,
        "blocks_by_cell": by_cell,
        "blocks_by_id": by_id,
        "blocks_total": len(blocks),
    }


def _checkins_by_ref(tenant_id: uuid.UUID) -> dict[str, list[dict[str, Any]]]:
    rows = (
        OkrCheckin.query.filter_by(tenant_id=tenant_id)
        .order_by(OkrCheckin.recorded_at.asc())
        .all()
    )
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row.ref_id), []).append(
            {
                "value": row.value,
                "recorded_at": row.recorded_at.isoformat() if row.recorded_at else None,
                "source": row.source,
            }
        )
    return grouped


def _activities_by_kr(tenant_id: uuid.UUID) -> dict[str, dict[str, Any]]:
    rows = (
        db.session.query(TdAtividade, TdSprint.title)
        .join(TdSprint, TdAtividade.sprint_id == TdSprint.id)
        .filter(TdAtividade.tenant_id == tenant_id)
        .order_by(TdAtividade.created_at.asc())
        .all()
    )
    grouped: dict[str, dict[str, Any]] = {}
    for activity, sprint_title in rows:
        bucket = grouped.setdefault(
            str(activity.key_result_id),
            {"counts": {status: 0 for status in ACTIVITY_STATUSES}, "total": 0, "items": []},
        )
        status = activity.status if activity.status in bucket["counts"] else "Backlog"
        bucket["counts"][status] = bucket["counts"].get(status, 0) + 1
        bucket["total"] += 1
        if len(bucket["items"]) < 5:
            bucket["items"].append(
                {
                    "id": str(activity.id),
                    "title": activity.title,
                    "sprint": sprint_title,
                    "status": activity.status,
                }
            )
    return grouped


def _challenges_by_kr(tenant_id: uuid.UUID) -> dict[str, list[dict[str, Any]]]:
    sprints = (
        TdSprint.query.filter_by(tenant_id=tenant_id)
        .options(joinedload(TdSprint.atividades))
        .all()
    )
    grouped: dict[str, list[dict[str, Any]]] = {}
    for sprint in sprints:
        payload = {
            "id": str(sprint.id),
            "title": sprint.title,
            "origin": ORIGIN_LABELS.get(sprint.origin_type, sprint.origin_type),
            "stage": STAGE_LABELS.get(sprint.kanban_stage, sprint.kanban_stage),
        }
        for kr_id in sprint.resolved_kr_ids():
            grouped.setdefault(kr_id, []).append(payload)
    return grouped


def build_okr_dashboard(
    tenant_id: uuid.UUID,
    *,
    seeded: bool = False,
    today: date | None = None,
) -> dict[str, Any]:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant
    from app.database.models import Tenant
    from app.services.okr_period import calendar_status, period_snapshot

    clock = today or date.today()
    period = period_snapshot(db.session.get(Tenant, tenant_id), clock)
    framework = resolve_framework_for_tenant(tenant_id)
    framework_id = framework.id if framework else None
    maps = _framework_maps(framework_id)
    submission = latest_completed_submission(tenant_id)
    has_round = submission is not None and bool(submission.pdim_pres)
    cells = cell_scores_for_submission(submission) if has_round else []
    cell_index = {(row["dimension_key"], row["domain_key"]): row for row in cells}
    checkins = _checkins_by_ref(tenant_id)
    activities = _activities_by_kr(tenant_id)
    challenges = _challenges_by_kr(tenant_id)
    sector_key = sector_dimension_key(tenant_id)

    drivers = (
        OkrDriver.query.filter_by(tenant_id=tenant_id)
        .order_by(OkrDriver.sort_order.asc(), OkrDriver.name.asc())
        .all()
    )

    covered: set[tuple[str, str]] = set()
    block_ids_used: set[str] = set()
    measured_progress: list[float] = []
    on_pace = 0
    closing_next = 0
    automatic = 0
    driver_payloads: list[dict[str, Any]] = []
    kr_lookup: dict[str, dict[str, Any]] = {}

    objective_count = 0
    kr_count = 0

    for driver in drivers:
        dimension = maps["dimensions"].get(driver.dimension_key or "")
        presente = _dimension_score(submission.pdim_pres if submission else None, driver.dimension_key)
        objective_rows = []
        maturity_target = None
        risk = 0
        attention = 0
        progress_values: list[float] = []
        for objective in driver.objectives:
            objective_count += 1
            kr_rows = []
            for index, kr in enumerate(objective.key_results, start=1):
                kr_count += 1
                code = f"{driver.dimension_key}-{index}" if driver.dimension_key else f"KR-{index}"
                domain_key = (kr.domain_key or "").lower() or None
                domain_row = maps["domains"].get(domain_key or "")
                block = maps["blocks_by_id"].get(str(kr.framework_block_id)) if kr.framework_block_id else None
                if kr.framework_block_id:
                    block_ids_used.add(str(kr.framework_block_id))
                if driver.dimension_key and domain_key:
                    covered.add((driver.dimension_key, domain_key))
                cell = cell_index.get((driver.dimension_key, domain_key)) if domain_key else None
                progress = _pace_pct(kr.current_value, kr.start_value, kr.target_value)
                awaiting_next = kr.kr_type == "maturidade" and (
                    not has_round
                    or kr.baseline_submission_id is None
                    or (submission is not None and kr.baseline_submission_id == submission.id)
                )
                if awaiting_next:
                    status = "Fecha na próxima rodada"
                    closing_next += 1
                    bar = {
                        "mode": "escala",
                        "fill_pct": _scale_pct(kr.current_value),
                        "mark_pct": _scale_pct(kr.target_value),
                    }
                else:
                    status = calendar_status(
                        progress,
                        period["expected_pct"],
                        before_start=period["before_start"],
                    )
                    fill = 0.0 if progress is None else max(0.0, min(100.0, progress))
                    bar = {
                        "mode": "ritmo",
                        "fill_pct": round(fill, 1),
                        "mark_pct": period["expected_pct"],
                    }
                counts_for_pace = (
                    kr.kr_type != "maturidade"
                    and progress is not None
                    and not period["before_start"]
                )
                if counts_for_pace:
                    measured_progress.append(progress)
                    if status == "No ritmo":
                        on_pace += 1
                if not awaiting_next and progress is not None:
                    progress_values.append(progress)
                    if status == "Atenção":
                        attention += 1
                    elif status == "Em risco":
                        risk += 1
                if kr.measurement_source in AUTOMATIC_SOURCES:
                    automatic += 1
                if kr.kr_type == "maturidade" and kr.target_value:
                    maturity_target = kr.target_value
                activity = activities.get(str(kr.id)) or {
                    "counts": {status_name: 0 for status_name in ACTIVITY_STATUSES},
                    "total": 0,
                    "items": [],
                }
                payload = {
                    **kr.to_dict(),
                    "code": code,
                    "domain": (
                        {
                            "key": domain_key,
                            "name": domain_row.name_doma if domain_row else domain_key,
                            "vector": domain_row.vetor_estrategico if domain_row else None,
                        }
                        if domain_key
                        else None
                    ),
                    "block": _block_payload(block),
                    "progress_pct": progress if progress is not None else kr.progress_pct(),
                    "pace_pct": progress,
                    "status": status,
                    "bar": bar,
                    "cell": (
                        {
                            "pres": cell.get("pres"),
                            "urgency": cell.get("urgency"),
                            "urgency_label": cell.get("urgency_label"),
                            "n_questions": cell.get("n_questions"),
                        }
                        if cell
                        else None
                    ),
                    "checkins": checkins.get(str(kr.id), []),
                    "activities": activity,
                    "challenges": challenges.get(str(kr.id), []),
                    "automatic_soon": kr.measurement_source in SOON_SOURCES and not kr.metric_key,
                }
                kr_rows.append(payload)
                kr_lookup[str(kr.id)] = payload
            objective_rows.append({**objective.to_dict(), "key_results": kr_rows})

        if progress_values:
            card_progress = round(sum(progress_values) / len(progress_values), 1)
        elif presente is not None:
            card_progress = _scale_pct(presente)
        else:
            card_progress = None
        driver_payloads.append(
            {
                **driver.to_dict(),
                "perspective": dimension.perspective_dime if dimension else None,
                "long_description": (
                    (dimension.long_description or dimension.desc_dime) if dimension else None
                ),
                "is_sector_dimension": bool(sector_key and driver.dimension_key == sector_key),
                "presente": presente,
                "meta": maturity_target,
                "progress_pct": card_progress,
                "krs_at_risk": risk,
                "krs_attention": attention,
                "objectives": objective_rows,
                "kpis": [
                    {**kpi.to_dict(), "checkins": checkins.get(str(kpi.id), [])}
                    for kpi in driver.kpis
                ],
            }
        )

    dimension_rows = []
    for key in DIMENSION_ORDER:
        dimension = maps["dimensions"].get(key)
        dimension_rows.append(
            {
                "key": key,
                "name": dimension_display_name(dimension.name_dime if dimension else None, key),
            }
        )
    domain_rows = []
    for key in DOMAIN_ORDER:
        domain = maps["domains"].get(key)
        domain_rows.append(
            {
                "key": key,
                "name": domain.name_doma if domain else key,
                "vector": domain.vetor_estrategico if domain else None,
            }
        )

    coverage_cells = []
    lacunas = []
    for dimension in dimension_rows:
        for domain in domain_rows:
            pair = (dimension["key"], domain["key"])
            cell = cell_index.get(pair)
            pres = cell.get("pres") if cell else None
            urgency = cell.get("urgency") if cell else None
            priority = _priority(pres, urgency)
            kr_ids = [
                kr_id
                for kr_id, payload in kr_lookup.items()
                if payload.get("domain")
                and payload["domain"]["key"] == domain["key"]
                and payload["code"].startswith(f"{dimension['key']}-")
            ]
            group = maps["blocks_by_cell"].get(pair) or []
            first = group[0] if group else None
            entry = {
                "dimension_key": dimension["key"],
                "domain_key": domain["key"],
                "kr_ids": kr_ids,
                "pres": pres,
                "urgency": urgency,
                "urgency_label": cell.get("urgency_label") if cell else None,
                "priority": priority,
                "is_gap": (not kr_ids) and priority is not None and priority >= 5.5,
                "block": _block_payload(first),
                "other_block_count": max(0, len(group) - 1),
                "other_block_names": [row.name_bloc for row in group[1:]],
            }
            coverage_cells.append(entry)
            if entry["is_gap"]:
                lacunas.append(entry)
    lacunas.sort(key=lambda row: row["priority"] or 0, reverse=True)

    activities_total = TdAtividade.query.filter_by(tenant_id=tenant_id).count()
    activities_linked = sum(bucket["total"] for bucket in activities.values())
    avg_progress = (
        round(sum(measured_progress) / len(measured_progress), 1) if measured_progress else None
    )

    return {
        "seeded": seeded,
        "awaits_round": not has_round,
        "period": period,
        "drivers": driver_payloads,
        "summary": {
            "on_pace": on_pace,
            "measured": len(measured_progress),
            "closing_next_round": closing_next,
            "avg_progress": avg_progress,
            "activities_linked": activities_linked,
            "activities_total": activities_total,
            "automatic": automatic,
            "lacunas": len(lacunas),
        },
        "coverage": {
            "dimensions": dimension_rows,
            "domains": domain_rows,
            "cells": coverage_cells,
            "lacunas": lacunas,
        },
        "used": {
            "drivers": len(drivers),
            "objectives": objective_count,
            "key_results": kr_count,
            "cells_covered": len(covered),
            "cells_total": len(DIMENSION_ORDER) * len(DOMAIN_ORDER),
            "blocks_used": len(block_ids_used),
            "blocks_total": maps["blocks_total"],
        },
        "sector_reference": _sector_reference(tenant_id),
    }


def _sector_reference(tenant_id: uuid.UUID) -> dict[str, Any]:
    try:
        from app.services.sector_benchmark import company_reference_map

        return company_reference_map(tenant_id)
    except Exception:
        return {}


def framework_catalog(tenant_id: uuid.UUID) -> dict[str, Any]:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    maps = _framework_maps(framework.id if framework else None)
    sector_key = sector_dimension_key(tenant_id)
    dimensions = []
    for key in DIMENSION_ORDER:
        row = maps["dimensions"].get(key)
        if row is None and not maps["dimensions"]:
            name = FALLBACK_DIMENSION_NAMES[key]
        else:
            name = dimension_display_name(row.name_dime if row else None, key)
        dimensions.append(
            {
                "key": key,
                "name": name,
                "perspective": row.perspective_dime if row else None,
                "long_description": (row.long_description or row.desc_dime) if row else None,
                "is_sector_dimension": bool(sector_key and key == sector_key),
            }
        )
    domains = []
    for key in DOMAIN_ORDER:
        row = maps["domains"].get(key)
        domains.append(
            {
                "key": key,
                "name": row.name_doma if row else key,
                "vector": row.vetor_estrategico if row else None,
            }
        )
    cells = []
    for dimension in dimensions:
        for domain in domains:
            group = maps["blocks_by_cell"].get((dimension["key"], domain["key"])) or []
            cells.append(
                {
                    "dimension_key": dimension["key"],
                    "domain_key": domain["key"],
                    "blocks": [
                        {
                            "id": str(block.id),
                            "name": block.name_bloc,
                            "deliverables": [
                                item.name_derv
                                for item in sorted(
                                    block.deliverables or [],
                                    key=lambda row: (
                                        (row.legacy_id_derv is None),
                                        row.legacy_id_derv or 0,
                                        row.name_derv,
                                    ),
                                )
                            ],
                        }
                        for block in group
                    ],
                }
            )
    return {"dimensions": dimensions, "domains": domains, "cells": cells}
