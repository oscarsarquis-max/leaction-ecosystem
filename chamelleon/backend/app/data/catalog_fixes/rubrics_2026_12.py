"""Religa as escalas de dezembro de 2026 à proposta validada.

A proposta não é editada aqui. O comando e o seed chamam ``apply_catalog_fixes``
depois de importar. Rodar de novo não acrescenta histórico nem regrava a marca.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.database.models import AssessmentItem, AssessmentResponse, Tenant, db

TARGET_FRAMEWORKS = ("educacao-v1", "construcao-civil-v1", "telecomunicacoes-v1")
MARK = "2026-12"
MOTIVO = "correção 2026-12"
ANCHORS = {
    12: ("P", "Aversa", "Ousada"),
    44: ("P", "Nenhuma", "Visionária"),
    85: ("F", "Sem Previsão", "Curto Prazo (T)"),
    91: ("P", "Inexistente", "Referencial"),
    99: ("P", "Subjetiva", "Otimizada"),
}


class CatalogFixError(RuntimeError):
    """A escala gravada não ficou igual à proposta."""


@dataclass(frozen=True)
class ProposedGrade:
    grade: int
    label: str
    description: str


@dataclass(frozen=True)
class ProposedQuestion:
    legacy_id: int
    prefu: str
    grades: tuple[ProposedGrade, ...]

    def rubric(self) -> list[dict[str, Any]]:
        return [
            {"grade": grade.grade, "label": grade.label, "description": grade.description}
            for grade in self.grades
        ]

    def options(self) -> list[dict[str, Any]]:
        return [
            {
                "text": grade.label,
                "label": grade.label,
                "label_rubr": grade.label,
                "description": grade.description,
                "desc_rubr": grade.description,
                "weight": grade.grade,
                "grad_rubr": grade.grade,
                "display_order": grade.grade + 1,
            }
            for grade in self.grades
        ]


def proposal_csv_path() -> Path:
    """A cópia do repositório. No servidor publicado, a cópia que viaja com o app."""
    packaged = Path(__file__).resolve().parent / "proposta-rubricas.csv"
    repo = Path(__file__).resolve().parents[4] / "infra" / "data" / "catalog_fixes" / "proposta-rubricas.csv"
    if repo.is_file() and packaged.is_file() and repo.read_bytes() != packaged.read_bytes():
        raise CatalogFixError("As duas cópias da proposta de rubricas divergem.")
    if repo.is_file():
        return repo
    if packaged.is_file():
        return packaged
    raise CatalogFixError("Proposta de rubricas ausente.")


def _split_grade(cell: str, legacy_id: int, grade: int) -> ProposedGrade:
    text = (cell or "").strip()
    label, separator, description = text.partition(" | ")
    if not separator or not label.strip() or not description.strip():
        raise CatalogFixError(f"Pergunta {legacy_id}, grau {grade}: célula sem 'rótulo | descrição'.")
    return ProposedGrade(grade=grade, label=label.strip(), description=description.strip())


def load_proposal() -> dict[int, ProposedQuestion]:
    path = proposal_csv_path()
    questions: dict[int, ProposedQuestion] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        for row in reader:
            legacy_id = int(row["id_ques"])
            prefu = (row.get("pf_proposto") or "").strip().upper()
            if prefu not in {"P", "F"}:
                raise CatalogFixError(f"Pergunta {legacy_id}: pf_proposto inválido.")
            grades = tuple(_split_grade(row.get(f"grau_{grade}_proposto") or "", legacy_id, grade) for grade in range(6))
            if len({grade.grade for grade in grades}) != 6:
                raise CatalogFixError(f"Pergunta {legacy_id}: graus repetidos.")
            if legacy_id in questions:
                raise CatalogFixError(f"Pergunta {legacy_id} repetida na proposta.")
            questions[legacy_id] = ProposedQuestion(legacy_id=legacy_id, prefu=prefu, grades=grades)
    if len(questions) != 43:
        raise CatalogFixError(f"A proposta tem {len(questions)} perguntas; o esperado é 43.")
    for legacy_id, (prefu, first, last) in ANCHORS.items():
        question = questions.get(legacy_id)
        if question is None or question.prefu != prefu or question.grades[0].label != first or question.grades[5].label != last:
            raise CatalogFixError(f"A âncora {legacy_id} da proposta não confere.")
    return questions


def legacy_id_of(item: AssessmentItem) -> int | None:
    raw = item.legacy_id_ques
    if raw is None:
        raw = (item.item_metadata or {}).get("legacy_id_ques")
    try:
        return int(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None


def current_prefu(item: AssessmentItem) -> str:
    prefu = str((item.item_metadata or {}).get("prefu_ques") or "").upper()
    if prefu in {"P", "F"}:
        return prefu
    if "(Futuro)" in (item.axis or ""):
        return "F"
    return "P"


def axis_for_prefu(axis: str, prefu: str) -> str:
    label = "Futuro" if prefu == "F" else "Presente"
    base = axis or ""
    for suffix in (" (Presente)", " (Futuro)"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return f"{base} ({label})" if base else label


def _grade_number(raw: dict[str, Any], fallback: int) -> int | None:
    for key in ("grade", "grad_rubr", "weight"):
        if raw.get(key) is None or raw.get(key) == "":
            continue
        try:
            return int(raw.get(key))
        except (TypeError, ValueError):
            return None
    return fallback


def canonical_grades(raw_rows: list[dict[str, Any]] | None, *, from_options: bool) -> tuple[tuple[int, str, str], ...]:
    found: dict[int, tuple[str, str]] = {}
    for index, raw in enumerate(raw_rows or []):
        if not isinstance(raw, dict):
            continue
        grade = _grade_number(raw, index)
        if grade is None:
            continue
        label = (raw.get("label") or raw.get("label_rubr") or raw.get("text") or "").strip()
        description = (raw.get("description") or raw.get("desc_rubr") or "").strip()
        found[grade] = (label, description)
    return tuple((grade, found[grade][0], found[grade][1]) for grade in sorted(found))


def stored_grades(item: AssessmentItem) -> tuple[tuple[int, str, str], ...]:
    if item.rubric_grades:
        return canonical_grades(item.rubric_grades, from_options=False)
    return canonical_grades(item.options, from_options=True)


def desired_grades(question: ProposedQuestion) -> tuple[tuple[int, str, str], ...]:
    return tuple((grade.grade, grade.label, grade.description) for grade in question.grades)


def item_matches(item: AssessmentItem, question: ProposedQuestion) -> bool:
    meta = item.item_metadata or {}
    temporal = "future" if question.prefu == "F" else "present"
    stored_temporal = str(meta.get("temporal_key") or "")
    return (
        stored_grades(item) == desired_grades(question)
        and canonical_grades(item.options, from_options=True) == desired_grades(question)
        and current_prefu(item) == question.prefu
        and (item.axis or "") == axis_for_prefu(item.axis or "", question.prefu)
        and stored_temporal in {"", temporal}
    )


def _history_grades(item: AssessmentItem) -> list[dict[str, Any]]:
    rows = item.rubric_grades if item.rubric_grades else item.options
    return [
        {"grade": grade, "label": label, "description": description}
        for grade, label, description in canonical_grades(rows, from_options=not item.rubric_grades)
    ]


def _apply_item(item: AssessmentItem, question: ProposedQuestion) -> None:
    meta = dict(item.item_metadata or {})
    history = list(meta.get("rubric_history") or [])
    history.append(
        {
            "data": datetime.now(timezone.utc).date().isoformat(),
            "motivo": MOTIVO,
            "graus": _history_grades(item),
            "prefu_anterior": current_prefu(item),
        }
    )
    meta["rubric_history"] = history
    meta["prefu_ques"] = question.prefu
    meta["temporal_key"] = "future" if question.prefu == "F" else "present"
    item.item_metadata = meta
    item.axis = axis_for_prefu(item.axis or "", question.prefu)
    item.rubric_grades = question.rubric()
    item.options = question.options()


def _tenant_names(tenant_ids: set[Any]) -> dict[Any, str]:
    if not tenant_ids:
        return {}
    return {row.id: row.name for row in Tenant.query.filter(Tenant.id.in_(tenant_ids)).all()}


def _response_report(
    items: list[AssessmentItem],
    prefu_snapshot: dict[Any, str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_id = {item.id: item for item in items}
    if not by_id:
        return [], []
    responses = AssessmentResponse.query.filter(AssessmentResponse.assessment_item_id.in_(by_id)).all()
    names = _tenant_names({row.tenant_id for row in responses})
    counts: dict[str, int] = {}
    question_85: list[dict[str, Any]] = []
    for response in responses:
        item = by_id[response.assessment_item_id]
        tenant = names.get(response.tenant_id) or str(response.tenant_id)
        counts[tenant] = counts.get(tenant, 0) + 1
        if legacy_id_of(item) == 85:
            question_85.append(
                {
                    "tenant": tenant,
                    "framework_id": item.framework_id,
                    "selected_value": response.selected_value,
                    "prefu_antes": (prefu_snapshot or {}).get(item.id, current_prefu(item)),
                }
            )
    by_tenant = [{"tenant": name, "respostas": counts[name]} for name in sorted(counts)]
    return by_tenant, question_85


def apply_catalog_fixes(
    *,
    framework_ids: list[str] | None = None,
    dry_run: bool = False,
    mark_responses: bool = True,
    commit: bool = False,
) -> dict[str, Any]:
    """Grava a proposta nos itens encontrados. Não altera nota nem justificativa."""
    questions = load_proposal()
    ids = list(framework_ids or TARGET_FRAMEWORKS)
    items = AssessmentItem.query.filter(AssessmentItem.framework_id.in_(ids)).all()
    grouped: dict[str, dict[int, list[AssessmentItem]]] = {framework_id: {} for framework_id in ids}
    for item in items:
        legacy_id = legacy_id_of(item)
        if legacy_id not in questions:
            continue
        grouped.setdefault(item.framework_id, {}).setdefault(legacy_id, []).append(item)

    missing = sorted(set(questions) - set(grouped.get("educacao-v1", {}))) if "educacao-v1" in ids else []
    if missing and not dry_run:
        raise CatalogFixError(
            "educacao-v1 sem as perguntas " + ", ".join(str(legacy_id) for legacy_id in missing)
        )

    changed_items: list[AssessmentItem] = []
    changes: list[dict[str, Any]] = []
    prefu_snapshot: dict[Any, str] = {}
    unchanged = 0
    for framework_id in ids:
        for legacy_id, question in questions.items():
            found = grouped.get(framework_id, {}).get(legacy_id) or []
            if not found:
                continue
            for item in found:
                if item_matches(item, question):
                    unchanged += 1
                    continue
                before = stored_grades(item)
                prefu_snapshot[item.id] = current_prefu(item)
                changes.append(
                    {
                        "framework_id": framework_id,
                        "legacy_id": legacy_id,
                        "item_id": str(item.id),
                        "prefu_antes": current_prefu(item),
                        "prefu_depois": question.prefu,
                        "rotulos_antes": [label for _grade, label, _description in before],
                        "rotulos_depois": [grade.label for grade in question.grades],
                    }
                )
                changed_items.append(item)
                if not dry_run:
                    _apply_item(item, question)

    by_tenant, _changed_85 = _response_report(changed_items, prefu_snapshot)
    items_85 = [item for framework_items in grouped.values() for item in framework_items.get(85, [])]
    _ignored, question_85 = _response_report(items_85, prefu_snapshot)
    if not dry_run and mark_responses and changed_items:
        changed_ids = [item.id for item in changed_items]
        for response in AssessmentResponse.query.filter(
            AssessmentResponse.assessment_item_id.in_(changed_ids)
        ).all():
            raw = dict(response.raw_response) if isinstance(response.raw_response, dict) else {}
            if raw.get("escala_revisada") == MARK:
                continue
            raw["escala_revisada"] = MARK
            response.raw_response = raw

    if commit and not dry_run:
        db.session.commit()

    return {
        "dry_run": dry_run,
        "changed": changes,
        "unchanged": unchanged,
        "missing_in_education": missing,
        "responses_by_tenant": by_tenant,
        "questao_85": question_85,
    }


def apply_and_check(*, framework_ids: list[str] | None = None) -> dict[str, Any]:
    """Usado pelo seed e pelo importador. Quem chama dá o commit."""
    report = apply_catalog_fixes(framework_ids=framework_ids, mark_responses=True, commit=False)
    assert_catalog_matches(framework_ids=framework_ids)
    return report


def assert_catalog_matches(*, framework_ids: list[str] | None = None) -> None:
    """Falha se uma pergunta corrigida voltar sem os 6 graus ou com outra escala."""
    questions = load_proposal()
    ids = list(framework_ids or TARGET_FRAMEWORKS)
    problems: list[str] = []
    items = AssessmentItem.query.filter(AssessmentItem.framework_id.in_(ids)).all()
    for item in items:
        legacy_id = legacy_id_of(item)
        question = questions.get(legacy_id) if legacy_id is not None else None
        if question is None:
            continue
        grades = stored_grades(item)
        numbers = [grade for grade, _label, _description in grades]
        if numbers != list(range(6)):
            problems.append(f"{item.framework_id} {legacy_id}: sem 6 graus únicos de 0 a 5")
            continue
        option_grades = canonical_grades(item.options, from_options=True)
        rubric_grades = canonical_grades(item.rubric_grades, from_options=False)
        if option_grades != rubric_grades:
            problems.append(f"{item.framework_id} {legacy_id}: rubric_grades e options divergem")
        if grades != desired_grades(question) or current_prefu(item) != question.prefu:
            problems.append(f"{item.framework_id} {legacy_id}: escala diferente da corrigida")
    if problems:
        raise CatalogFixError("; ".join(problems))
