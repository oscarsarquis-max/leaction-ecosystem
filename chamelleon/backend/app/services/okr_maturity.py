"""Sincroniza o KR de maturidade com o presente da última rodada. O futuro é urgência, não meta."""

from __future__ import annotations

import uuid
from typing import Any

from app.database.models import (
    AssessmentItem,
    AssessmentResponse,
    AssessmentSubmission,
    db,
)
from app.models.okr_models import OkrCheckin, OkrDriver, OkrKeyResult, OkrObjective
from app.services.okr_framework_matrix import KEY_TO_LEGACY
from app.services.paneldx_maturity_calculator import compute_cell_scores

_CELL_CACHE: dict[str, list[dict[str, Any]]] = {}


def record_checkin(
    tenant_id: uuid.UUID,
    kind: str,
    ref_id: uuid.UUID,
    value: float,
    source: str | None,
) -> None:
    db.session.add(
        OkrCheckin(
            tenant_id=tenant_id,
            kind=kind,
            ref_id=ref_id,
            value=float(value),
            source=source,
        )
    )


def suggested_maturity_target(present: float) -> float:
    """Meta sugerida: presente + 0,7, no máximo 5, com uma casa."""
    return round(min(5.0, float(present) + 0.7), 1)


def _dimension_score(blob: dict | None, dimension_key: str | None) -> float | None:
    if not blob or not dimension_key:
        return None
    legacy = KEY_TO_LEGACY.get(dimension_key)
    if legacy is None:
        return None
    raw = blob.get(legacy)
    if raw is None and legacy.isdigit():
        raw = blob.get(int(legacy))
    if raw is None:
        return None
    try:
        return round(float(raw), 2)
    except (TypeError, ValueError):
        return None


def latest_completed_submission(tenant_id: uuid.UUID) -> AssessmentSubmission | None:
    return (
        AssessmentSubmission.query.filter_by(tenant_id=tenant_id, status="completed")
        .order_by(AssessmentSubmission.created_at.desc())
        .first()
    )


def answers_for_submission(submission: AssessmentSubmission) -> list[dict[str, Any]]:
    responses = AssessmentResponse.query.filter_by(submission_id=submission.id).all()
    if not responses:
        return []
    item_ids = [row.assessment_item_id for row in responses]
    from app.services.education_pairs import items_for_submission

    items = items_for_submission(
        submission,
        AssessmentItem.query.filter(AssessmentItem.id.in_(item_ids)).all(),
    )
    by_id = {item.id: item for item in items}
    answers: list[dict[str, Any]] = []
    for response in responses:
        item = by_id.get(response.assessment_item_id)
        meta = (item.item_metadata or {}) if item else {}
        answers.append(
            {
                "id_dime": meta.get("legacy_id_dime") or meta.get("id_dime"),
                "id_doma": meta.get("legacy_id_doma") or meta.get("id_doma"),
                "dimension_key": meta.get("dimension_key"),
                "domain_key": meta.get("domain_key"),
                "prefu_ques": meta.get("prefu_ques"),
                "grad_ques": response.selected_value,
            }
        )
    return answers


def cell_scores_for_submission(submission: AssessmentSubmission | None) -> list[dict[str, Any]]:
    if submission is None:
        return []
    stamp = ""
    if submission.evaluated_at:
        stamp = submission.evaluated_at.isoformat()
    elif submission.created_at:
        stamp = submission.created_at.isoformat()
    cache_key = f"{submission.id}:{stamp}"
    cached = _CELL_CACHE.get(cache_key)
    if cached is not None:
        return cached
    scores = compute_cell_scores(answers_for_submission(submission))
    _CELL_CACHE[cache_key] = scores
    if len(_CELL_CACHE) > 24:
        _CELL_CACHE.pop(next(iter(_CELL_CACHE)))
    return scores


def sync_maturity_krs(tenant_id: uuid.UUID | str, *, commit: bool = True) -> int:
    """Grava o presente da dimensão nos KRs de maturidade. Só preserva meta marcada pelo gestor.

    Sem rodada concluída, os valores ficam como estão.
    """
    resolved = tenant_id if isinstance(tenant_id, uuid.UUID) else uuid.UUID(str(tenant_id))
    submission = latest_completed_submission(resolved)
    if submission is None or not submission.pdim_pres:
        return 0

    rows = (
        db.session.query(OkrKeyResult, OkrDriver)
        .join(OkrObjective, OkrKeyResult.objective_id == OkrObjective.id)
        .join(OkrDriver, OkrObjective.driver_id == OkrDriver.id)
        .filter(
            OkrKeyResult.tenant_id == resolved,
            OkrKeyResult.kr_type == "maturidade",
            OkrDriver.dimension_key.isnot(None),
        )
        .all()
    )
    changed = 0
    for kr, driver in rows:
        present = _dimension_score(submission.pdim_pres, driver.dimension_key)
        if present is None:
            continue
        if kr.start_value is None:
            kr.start_value = present
            kr.baseline_submission_id = submission.id
        if abs(float(kr.current_value or 0) - present) >= 0.001:
            record_checkin(resolved, "kr", kr.id, present, "diagnostico")
            kr.current_value = present
            changed += 1
        if not kr.target_customized:
            kr.target_value = suggested_maturity_target(present)
    if commit:
        db.session.commit()
    else:
        db.session.flush()
    return changed
