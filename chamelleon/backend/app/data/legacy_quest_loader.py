"""Carrega questões universais de banco legado ou catálogo estático."""

from __future__ import annotations

import copy
import logging
import re
from typing import Any

from app.data.rubric_patterns import default_maturity_options, from_ctdi_rubrica
from app.core.sector_constants import (
    DEFAULT_SECTOR_ACRONYM,
    DEFAULT_SECTOR_ACTION_NAME,
    DEFAULT_SECTOR_FULL_LABEL,
    DEFAULT_SECTOR_LEGACY_SETOR,
    DOMAIN_NAMES_PT,
    SECTOR_LEGACY_DIME_ID,
)
from app.core.framework_definitions import FRAMEWORK_KNOWLEDGE, DOMAIN_NAMES_BY_KEY
from app.data.legacy_snapshot import questions as snapshot_questions
from app.data.legacy_snapshot import rubrics_for as snapshot_rubrics
from app.data.legacy_snapshot import snapshot_available
from app.data.universal_quest_catalog import (
    DIMENSION_META,
    axis_label,
    get_universal_assessment_items,
)

logger = logging.getLogger(__name__)

LEGACY_DOMA_TO_KEY: dict[int, str] = {
    1: "ds",
    2: "bm",
    3: "ic",
    4: "dc",
    5: "cc",
    6: "dg",
    7: "dp",
    8: "cap",
    9: "dm",
}

LEGACY_DIME_TO_KEY: dict[int, str] = {
    1: "SV",
    2: "HC",
    3: "FS",
    4: "LA",
    5: "DA",
}

_EDUCATION_TERMS_IN_TEXT = re.compile(
    r"(?i)\b(educa[çc][ãa]o|educacional|educacionais)\b"
)

_UNIVERSAL_PHRASE_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)\bno setor educacional\b"), "no mercado"),
    (re.compile(r"(?i)\bdo setor educacional\b"), "do setor"),
    (re.compile(r"(?i)\bprodutos ou servi[cç]os educacionais\b"), "produtos ou serviços"),
    (re.compile(r"(?i)\bexperi[eê]ncias educacionais\b"), "experiências de clientes e usuários"),
    (re.compile(r"(?i)\bservi[cç]os educacionais\b"), "serviços"),
    (re.compile(r"(?i)\bofertas educacionais\b"), "ofertas"),
    (re.compile(r"(?i)\btend[eê]ncias educacionais\b"), "tendências de mercado"),
    (re.compile(r"(?i)\bsegmentos educacionais\b"), "segmentos de mercado"),
    (re.compile(r"(?i)\btecnol[oó]gicas ou educacionais\b"), "tecnológicas"),
    (re.compile(r"(?i)\bregulat[oó]rias, tecnol[oó]gicas ou educacionais\b"), "regulatórias ou tecnológicas"),
]

UNIVERSAL_AXIS_PREFIXES = ("SV —", "HC —", "FS —", "DA —", "SV -", "HC -", "FS -", "DA -")


def is_universal_assessment_axis(axis: str | None) -> bool:
    text = (axis or "").strip()
    return text.startswith(UNIVERSAL_AXIS_PREFIXES)


def sanitize_universal_question_text(text: str | None) -> str:
    """Neutraliza referências educacionais — dimensões universais devem ser setoriais."""
    if not text:
        return ""
    cleaned = str(text)
    for pattern, replacement in _UNIVERSAL_PHRASE_REPLACEMENTS:
        cleaned = pattern.sub(replacement, cleaned)
    cleaned = _EDUCATION_TERMS_IN_TEXT.sub("", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\s+([,.;:])", r"\1", cleaned)
    cleaned = re.sub(r",\s*,", ",", cleaned)
    cleaned = re.sub(r"\s+ou\s*\.", ".", cleaned)
    return cleaned.strip()


def _normalize_legacy_setor(setor: str | None) -> str:
    if not setor:
        return ""
    text = setor.strip().upper()
    for src, dst in (("Ç", "C"), ("Ã", "A"), ("Ó", "O"), ("É", "E"), ("Í", "I")):
        text = text.replace(src, dst)
    return text


def is_education_legacy_setor(setor: str | None) -> bool:
    """True quando setor_ques legado aponta para Educação (LA)."""
    return _normalize_legacy_setor(setor) == "EDUCACAO"


def _apply_new_framework_universal_hygiene(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Higieniza enunciados universais herdados por frameworks novos (não Educação)."""
    hygienized: list[dict[str, Any]] = []
    for item in items:
        entry = copy.deepcopy(item)
        meta = dict(entry.get("metadata") or {})
        original_text = entry.get("question_text") or ""
        cleaned_text = sanitize_universal_question_text(original_text)
        if cleaned_text != original_text:
            meta["legacy_question_text"] = original_text
            meta["text_hygiene"] = "education_terms_removed"
        entry["metadata"] = meta
        entry["question_text"] = cleaned_text or original_text
        hygienized.append(entry)
    return hygienized


def _universal_question_rows() -> list[dict[str, Any]]:
    rows = []
    for row in snapshot_questions():
        if row.get("id_doma") is None:
            continue
        if int(row["id_dime"]) not in (1, 2, 3, 5):
            continue
        setor = row.get("setor_ques")
        if str(setor or "GERAL").upper() != "GERAL":
            continue
        if str(setor or "").strip().upper() in {"EDUCACAO", "EDUCAÇÃO"}:
            continue
        rows.append(row)
    rows.sort(
        key=lambda row: (
            int(row["id_dime"]),
            int(row["id_doma"]),
            str(row.get("prefu_ques") or ""),
            int(row["id_ques"]),
        )
    )
    return rows


def _load_from_legacy_database(*, for_new_framework: bool = False) -> list[dict[str, Any]] | None:
    """Importa questões universais do snapshot versionado."""
    if not snapshot_available():
        logger.error("Snapshot legado ausente. Catálogo universal não foi montado a partir do legado.")
        return None

    try:
        rows = _universal_question_rows()
        if not rows:
            return None

        if for_new_framework:
            rows = [
                row
                for row in rows
                if not is_education_legacy_setor(row.get("setor_ques"))
            ]
            if not rows:
                return None

        ques_ids = list({r["id_ques"] for r in rows})
        if LEGACY_DA_DC_FUTURE_QUES_ID not in ques_ids:
            ques_ids.append(LEGACY_DA_DC_FUTURE_QUES_ID)
        rubrics_by_ques = snapshot_rubrics(ques_ids)

        seen_ids: set[int] = set()
        items: list[dict[str, Any]] = []

        for row in rows:
            dim_key = LEGACY_DIME_TO_KEY.get(int(row["id_dime"]))
            dom_key = LEGACY_DOMA_TO_KEY.get(int(row["id_doma"]))
            if not dim_key or not dom_key:
                continue

            legacy_id = int(row["id_ques"])
            if legacy_id in seen_ids:
                continue
            seen_ids.add(legacy_id)

            prefu = (row.get("prefu_ques") or "P").upper()
            rubrics = rubrics_by_ques.get(row["id_ques"], [])
            options = _rubricas_to_options(rubrics)
            prefu_label = "Presente" if prefu == "P" else "Futuro"
            question_text = row["desc_ques"]
            if for_new_framework:
                question_text = sanitize_universal_question_text(question_text) or row["desc_ques"]

            metadata: dict[str, Any] = {
                "dimension_key": dim_key,
                "domain_key": dom_key,
                "prefu_ques": prefu,
                "temporal_key": "future" if prefu == "F" else "present",
                "legacy_id_ques": legacy_id,
                "legacy_id_dime": int(row["id_dime"]),
                "legacy_id_doma": int(row["id_doma"]),
                "is_presurvey_item": bool(row.get("presurvey_ques")),
                "origin": "legacy_database",
            }
            legacy_setor = row.get("setor_ques")
            if legacy_setor:
                metadata["legacy_setor_ques"] = legacy_setor
            if for_new_framework and question_text != row["desc_ques"]:
                metadata["legacy_question_text"] = row["desc_ques"]
                metadata["text_hygiene"] = "education_terms_removed"

            items.append(
                {
                    "axis": f"{axis_label(dim_key, dom_key)} ({prefu_label})",
                    "question_text": question_text,
                    "question_type": "multiple_choice",
                    "options": options,
                    "rubric_grades": _grades_from_rubrics(rubrics),
                    "is_presurvey_item": bool(row.get("presurvey_ques")),
                    "metadata": metadata,
                }
            )

        has_da_dc_future = any(
            (item.get("metadata") or {}).get("dimension_key") == "DA"
            and (item.get("metadata") or {}).get("domain_key") == "dc"
            and str((item.get("metadata") or {}).get("prefu_ques") or "").upper() == "F"
            for item in items
        )
        if not has_da_dc_future:
            items.append(_build_da_dc_future_gap_item(rubrics_by_ques))

        return items if items else None
    except Exception as exc:
        logger.warning("Falha ao ler questões do snapshot legado: %s", exc)
        return None


# PanelDX legado não cadastrou GERAL Futuro para DA × Cultura de Dados (id_dime=5, id_doma=4).
# Existe apenas id_ques=157 (setor EDUCACAO), filtrado na importação universal.
LEGACY_DA_DC_FUTURE_QUES_ID = 157
DA_DC_FUTURE_QUESTION_TEXT = (
    "Nossa infraestrutura de dados será capaz de garantir a coleta segura, "
    "a integridade e a proteção das informações organizacionais, "
    "em conformidade com exigências legais e avanços tecnológicos."
)


def _build_da_dc_future_gap_item(
    rubrics_by_ques: dict[int, list[dict[str, Any]]],
) -> dict[str, Any]:
    dim_key, dom_key = "DA", "dc"
    rubrics = rubrics_by_ques.get(LEGACY_DA_DC_FUTURE_QUES_ID, [])
    options = _rubricas_to_options(rubrics)
    return {
        "axis": f"{axis_label(dim_key, dom_key)} (Futuro)",
        "question_text": DA_DC_FUTURE_QUESTION_TEXT,
        "question_type": "multiple_choice",
        "options": options,
        "rubric_grades": _grades_from_rubrics(rubrics),
        "is_presurvey_item": False,
        "metadata": {
            "dimension_key": dim_key,
            "domain_key": dom_key,
            "prefu_ques": "F",
            "temporal_key": "future",
            "legacy_id_ques": LEGACY_DA_DC_FUTURE_QUES_ID,
            "legacy_id_dime": 5,
            "legacy_id_doma": 4,
            "origin": "legacy_gap_fill",
            "gap_reason": "PanelDX sem questão GERAL Futuro para DA/dc",
        },
    }


def _grades_from_rubrics(rubrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rubrica fiel: um grau 0–5 com rótulo e descrição, sem reescrever o texto."""
    grades: list[dict[str, Any]] = []
    for rub in rubrics or []:
        try:
            grade = int(rub.get("grad_rubr"))
        except (TypeError, ValueError):
            continue
        grades.append(
            {
                "grade": grade,
                "label": (rub.get("label_rubr") or "").strip(),
                "description": (rub.get("desc_rubr") or "").strip(),
            }
        )
    return grades


def keep_questions_by_legacy_id(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Uma linha por id_ques. Domínio e tempo iguais não fundem perguntas distintas."""
    seen: set[int] = set()
    kept: list[dict[str, Any]] = []
    for row in rows:
        try:
            legacy_id = int(row["id_ques"])
        except (KeyError, TypeError, ValueError):
            continue
        if legacy_id in seen:
            continue
        seen.add(legacy_id)
        kept.append(row)
    return kept


def _rubricas_to_options(rubrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not rubrics:
        return default_maturity_options()

    options: list[dict[str, Any]] = []
    for rub in rubrics:
        try:
            options.append(from_ctdi_rubrica(rub, display_order=len(options) + 1))
        except ValueError:
            continue

    return options or default_maturity_options()


def load_universal_assessment_items(*, for_new_framework: bool = False) -> list[dict[str, Any]]:
    """
    Importa questões universais: banco legado (se disponível) ou catálogo estático.

    for_new_framework=True exclui questões legadas marcadas como setor EDUCACAO.
    A higienização textual (cunho geral) é sempre aplicada às 4 dimensões universais.
    """
    from_db = _load_from_legacy_database(for_new_framework=for_new_framework)
    if from_db:
        items = from_db
        source = "snapshot legado"
    else:
        items = get_universal_assessment_items()
        source = "catálogo estático"
        logger.warning("Template genérico usado no catálogo universal: snapshot legado indisponível.")

    items = _apply_new_framework_universal_hygiene(items)
    logger.info(
        "Catálogo universal: %d questões de %s (enunciados neutros).",
        len(items),
        source,
    )
    return items


def _load_la_from_legacy_database() -> list[dict[str, Any]] | None:
    """Questões da dimensão LA (Educação) — id_dime=4, setor EDUCACAO."""
    if not snapshot_available():
        logger.error("Snapshot legado ausente. Questões LA não foram montadas a partir do legado.")
        return None

    try:
        rows = []
        for row in snapshot_questions():
            if int(row.get("id_dime") or 0) != int(SECTOR_LEGACY_DIME_ID):
                continue
            if row.get("id_doma") is None:
                continue
            if str(row.get("setor_ques") or "").upper() != str(DEFAULT_SECTOR_LEGACY_SETOR).upper():
                continue
            rows.append(row)
        rows.sort(
            key=lambda row: (
                int(row["id_doma"]),
                str(row.get("prefu_ques") or ""),
                int(row["id_ques"]),
            )
        )
        if not rows:
            return None

        rubrics_by_ques = snapshot_rubrics([r["id_ques"] for r in rows])

        seen_ids: set[int] = set()
        items: list[dict[str, Any]] = []
        for row in rows:
            dom_key = LEGACY_DOMA_TO_KEY.get(int(row["id_doma"]))
            if not dom_key:
                continue
            legacy_id = int(row["id_ques"])
            if legacy_id in seen_ids:
                continue
            seen_ids.add(legacy_id)
            prefu = (row.get("prefu_ques") or "P").upper()

            domain_name = DOMAIN_NAMES_PT.get(dom_key) or DOMAIN_NAMES_BY_KEY.get(dom_key, dom_key)
            prefu_label = "Presente" if prefu == "P" else "Futuro"
            temporal_key = "present" if prefu == "P" else "future"
            axis = (
                f"{DEFAULT_SECTOR_ACRONYM} — {DEFAULT_SECTOR_FULL_LABEL} / "
                f"{dom_key} — {domain_name} ({prefu_label})"
            )
            items.append(
                {
                    "axis": axis,
                    "question_text": row["desc_ques"],
                    "question_type": "multiple_choice",
                    "options": _rubricas_to_options(rubrics_by_ques.get(row["id_ques"], [])),
                    "rubric_grades": _grades_from_rubrics(rubrics_by_ques.get(row["id_ques"], [])),
                    "is_presurvey_item": bool(row.get("presurvey_ques")),
                    "metadata": {
                        "dimension_key": DEFAULT_SECTOR_ACRONYM,
                        "domain_key": dom_key,
                        "domain_name": domain_name,
                        "dimension_type": "sector",
                        "prefu_ques": prefu,
                        "temporal_key": temporal_key,
                        "legacy_id_ques": legacy_id,
                        "legacy_id_dime": SECTOR_LEGACY_DIME_ID,
                        "legacy_id_doma": int(row["id_doma"]),
                        "is_presurvey_item": bool(row.get("presurvey_ques")),
                        "sector": "educação",
                        "origin": "legacy_database_la",
                    },
                }
            )
        return items if items else None
    except Exception as exc:
        logger.warning("Falha ao ler questões LA do snapshot legado: %s", exc)
        return None


def _la_items_from_framework_knowledge() -> list[dict[str, Any]]:
    """Fallback estático — 9 domínios × Presente/Futuro a partir do template LA."""
    la_data = FRAMEWORK_KNOWLEDGE.get("LA") or {}
    items: list[dict[str, Any]] = []
    for domain_key, domain_data in (la_data.get("dominios") or {}).items():
        from app.core.framework_definitions import normalize_domain_key

        dom_key = normalize_domain_key(domain_key)
        domain_name = domain_data.get("nome") or DOMAIN_NAMES_BY_KEY.get(dom_key, dom_key)
        blocos = list((domain_data.get("blocos") or {}).keys())
        block_name = blocos[0] if blocos else domain_name
        block_desc = f"Capacidades de {domain_name} no contexto educacional."

        for prefu, temporal_key, prefu_label in (
            ("P", "present", "Presente"),
            ("F", "future", "Futuro"),
        ):
            if prefu == "P":
                qtext = (
                    f"Qual o nível atual de maturidade em {domain_name} "
                    f"na operação educacional (prática presente)?"
                )
            else:
                qtext = (
                    f"Qual a perspectiva de evolução/adopção em {domain_name} "
                    f"no contexto educacional (planejamento futuro)?"
                )
            axis = (
                f"{DEFAULT_SECTOR_ACRONYM} — {DEFAULT_SECTOR_FULL_LABEL} / "
                f"{dom_key} — {domain_name} ({prefu_label})"
            )
            items.append(
                {
                    "axis": axis,
                    "question_text": qtext,
                    "question_type": "multiple_choice",
                    "options": default_maturity_options(),
                    "metadata": {
                        "dimension_key": DEFAULT_SECTOR_ACRONYM,
                        "domain_key": dom_key,
                        "domain_name": domain_name,
                        "dimension_type": "sector",
                        "prefu_ques": prefu,
                        "temporal_key": temporal_key,
                        "block_name": block_name,
                        "block_description": block_desc,
                        "sector": "educação",
                        "origin": "framework_knowledge_la",
                    },
                }
            )
    return items


def load_la_sector_assessment_items() -> list[dict[str, Any]]:
    """Questões setoriais Educação (dimensão LA) — banco legado ou template estático."""
    from_db = _load_la_from_legacy_database()
    if from_db:
        logger.info("Catálogo LA/Educação: %d questões do snapshot legado.", len(from_db))
        return from_db

    static = _la_items_from_framework_knowledge()
    logger.warning(
        "Template genérico usado no catálogo LA/Educação: %d questões. Snapshot legado indisponível.",
        len(static),
    )
    return static


def _axis_for_legacy_row(dim_key: str, dom_key: str, prefu_label: str, domain_name: str) -> str:
    if dim_key == DEFAULT_SECTOR_ACRONYM:
        return (
            f"{DEFAULT_SECTOR_ACRONYM} — {DEFAULT_SECTOR_FULL_LABEL} / "
            f"{dom_key} — {domain_name} ({prefu_label})"
        )
    return f"{axis_label(dim_key, dom_key)} ({prefu_label})"


def _load_education_catalog_from_legacy() -> list[dict[str, Any]] | None:
    """Todas as perguntas do legado, uma linha por id_ques (GERAL e EDUCACAO)."""
    if not snapshot_available():
        logger.error("Snapshot legado ausente. Catálogo Educação não foi montado a partir do legado.")
        return None

    try:
        rows = [row for row in snapshot_questions() if row.get("id_doma") is not None]
        rows.sort(
            key=lambda row: (
                int(row["id_dime"]),
                int(row["id_doma"]),
                str(row.get("prefu_ques") or ""),
                int(row["id_ques"]),
            )
        )
        rows = keep_questions_by_legacy_id(rows)
        if not rows:
            return None

        rubrics_by_ques = snapshot_rubrics([r["id_ques"] for r in rows])

        items: list[dict[str, Any]] = []
        for row in rows:
            dim_key = LEGACY_DIME_TO_KEY.get(int(row["id_dime"]))
            dom_key = LEGACY_DOMA_TO_KEY.get(int(row["id_doma"]))
            if not dim_key or not dom_key:
                continue
            prefu = (row.get("prefu_ques") or "P").upper()
            prefu_label = "Presente" if prefu == "P" else "Futuro"
            domain_name = DOMAIN_NAMES_PT.get(dom_key) or DOMAIN_NAMES_BY_KEY.get(dom_key, dom_key)
            education = is_education_legacy_setor(row.get("setor_ques")) or dim_key == DEFAULT_SECTOR_ACRONYM
            rubrics = rubrics_by_ques.get(row["id_ques"], [])
            items.append(
                {
                    "axis": _axis_for_legacy_row(dim_key, dom_key, prefu_label, domain_name),
                    "question_text": row["desc_ques"],
                    "question_type": "multiple_choice",
                    "options": _rubricas_to_options(rubrics),
                    "rubric_grades": _grades_from_rubrics(rubrics),
                    "is_presurvey_item": bool(row.get("presurvey_ques")),
                    "metadata": {
                        "dimension_key": dim_key,
                        "domain_key": dom_key,
                        "domain_name": domain_name,
                        "dimension_type": "sector" if education else "universal",
                        "prefu_ques": prefu,
                        "temporal_key": "future" if prefu == "F" else "present",
                        "legacy_id_ques": int(row["id_ques"]),
                        "legacy_id_dime": int(row["id_dime"]),
                        "legacy_id_doma": int(row["id_doma"]),
                        "legacy_setor_ques": row.get("setor_ques"),
                        "is_presurvey_item": bool(row.get("presurvey_ques")),
                        "sector": "educação" if education else None,
                        "origin": "legacy_database_full",
                    },
                }
            )
        return items if items else None
    except Exception as exc:
        logger.warning("Falha ao ler o catálogo completo do snapshot legado: %s", exc)
        return None


def load_education_framework_questions() -> tuple[list[dict[str, Any]], str]:
    """Catálogo do framework Educação: as 162 perguntas do snapshot legado."""
    full = _load_education_catalog_from_legacy()
    if full:
        logger.info("Catálogo Educação: %d perguntas do snapshot legado.", len(full))
        return full, "legacy"
    fallback = load_universal_assessment_items() + load_la_sector_assessment_items()
    logger.warning(
        "Template genérico usado no catálogo Educação: %d perguntas. Snapshot legado indisponível.",
        len(fallback),
    )
    return fallback, "fallback"


def universal_dimensions_summary() -> list[dict[str, str]]:
    return [
        {
            "key": key,
            "name": meta["name"],
            "label": meta["label"],
        }
        for key, meta in DIMENSION_META.items()
    ]
