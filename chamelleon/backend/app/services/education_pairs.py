"""No educacao-v1, a escola responde só a pergunta educacional quando o par existe.

Construção e telecom não entram. A pergunta geral continua gravada; sai do
questionário da rodada nova. A rodada antiga guarda catalog_version 1 e segue
com as perguntas que ela respondeu.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.database.models import AssessmentItem, AssessmentResponse, AssessmentSubmission, db

EDUCATION_FRAMEWORK_ID = "educacao-v1"
CATALOG_FULL = 1
CATALOG_PAIRED = 2


def question_set(legacy_id: int | None) -> str | None:
    if legacy_id is None:
        return None
    try:
        number = int(legacy_id)
    except (TypeError, ValueError):
        return None
    if 91 <= number <= 162:
        return "EDUCACAO"
    if 1 <= number <= 90:
        return "GERAL"
    return None


def _cell_key(item: AssessmentItem) -> tuple[str, str, str] | None:
    meta = item.item_metadata or {}
    dimension = str(meta.get("dimension_key") or "").strip()
    domain = str(meta.get("domain_key") or "").strip().lower()
    temporal = str(meta.get("prefu_ques") or "P").strip().upper()[:1]
    if not dimension or not domain or temporal not in ("P", "F"):
        return None
    return dimension, domain, temporal


def pair_map(items: list[AssessmentItem]) -> dict[int, int]:
    """Pergunta geral -> gêmea educacional, na mesma dimensão, domínio e tempo.

    A gêmea é a educacional de menor id. Uma segunda educacional na mesma
    célula permanece ativa; não substitui outra geral.
    """
    grouped: dict[tuple[str, str, str], list[AssessmentItem]] = defaultdict(list)
    for item in items:
        key = _cell_key(item)
        if key is not None:
            grouped[key].append(item)

    marks: dict[int, int] = {}
    for rows in grouped.values():
        general = [row for row in rows if question_set(row.legacy_id_ques) == "GERAL"]
        education = [row for row in rows if question_set(row.legacy_id_ques) == "EDUCACAO"]
        if not general or not education:
            continue
        twin = min(int(row.legacy_id_ques) for row in education)
        for row in general:
            marks[int(row.legacy_id_ques)] = twin
    return marks


def is_superseded(item: AssessmentItem) -> bool:
    raw = (item.item_metadata or {}).get("superseded_by")
    return raw is not None and raw != ""


def catalog_version_of(submission: AssessmentSubmission | None) -> int:
    if submission is None:
        return CATALOG_PAIRED
    raw = getattr(submission, "catalog_version", None)
    if raw is None:
        return CATALOG_FULL
    try:
        return int(raw)
    except (TypeError, ValueError):
        return CATALOG_FULL


def uses_paired_catalog(submission: AssessmentSubmission | None, framework_id: str | None) -> bool:
    if framework_id != EDUCATION_FRAMEWORK_ID:
        return False
    return catalog_version_of(submission) >= CATALOG_PAIRED


def items_for_submission(
    submission: AssessmentSubmission | None,
    items: list[AssessmentItem],
) -> list[AssessmentItem]:
    framework_id = getattr(submission, "framework_id", None)
    if submission is None:
        framework_id = items[0].framework_id if items else None
        if framework_id != EDUCATION_FRAMEWORK_ID:
            return items
        return [item for item in items if not is_superseded(item)]
    if not uses_paired_catalog(submission, framework_id):
        return items
    return [item for item in items if not is_superseded(item)]


def responses_for_catalog(
    responses: list[AssessmentResponse],
    catalog: list[AssessmentItem],
) -> list[AssessmentResponse]:
    allowed = {item.id for item in catalog}
    return [row for row in responses if row.assessment_item_id in allowed]


def apply_education_pairs() -> dict[str, int]:
    """Marca a geral que tem gêmea. Não apaga linha nem resposta. Idempotente."""
    items = AssessmentItem.query.filter_by(framework_id=EDUCATION_FRAMEWORK_ID).all()
    if not items:
        return {"marked": 0, "cleared": 0, "drafts": 0}
    marks = pair_map(items)
    marked = 0
    cleared = 0
    for item in items:
        legacy = item.legacy_id_ques
        meta = dict(item.item_metadata or {})
        if legacy is not None and int(legacy) in marks:
            twin = marks[int(legacy)]
            if meta.get("superseded_by") != twin:
                meta["superseded_by"] = twin
                item.item_metadata = meta
                marked += 1
            continue
        if "superseded_by" in meta:
            meta.pop("superseded_by", None)
            item.item_metadata = meta
            cleared += 1

    drafts = 0
    open_rounds = AssessmentSubmission.query.filter_by(
        framework_id=EDUCATION_FRAMEWORK_ID,
        status="in_progress",
    ).all()
    for submission in open_rounds:
        if submission.catalog_version is None:
            submission.catalog_version = CATALOG_PAIRED
            drafts += 1
    if marked or cleared or drafts:
        db.session.commit()
    return {"marked": marked, "cleared": cleared, "drafts": drafts}


def stamp_new_submission(submission: AssessmentSubmission) -> None:
    if submission.framework_id == EDUCATION_FRAMEWORK_ID and submission.catalog_version is None:
        submission.catalog_version = CATALOG_PAIRED
