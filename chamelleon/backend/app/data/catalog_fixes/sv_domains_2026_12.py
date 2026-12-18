"""Devolve as perguntas 92–99 de Visão Compartilhada ao domínio do texto.

O legado gravou o domínio seguinte. A 91 e as de Urgência (127–135) já estão
certas e esta correção não as regrava. Rodar de novo não acrescenta histórico.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

from app.core.sector_constants import DOMAIN_NAMES_PT
from app.data.universal_quest_catalog import axis_label
from app.database.models import AssessmentItem, db
from app.services.education_pairs import EDUCATION_FRAMEWORK_ID

MARK = "2026-12-dominio-sv"
MOTIVO = "correção 2026-12 domínio visão compartilhada"
OTHER_FRAMEWORKS = ("construcao-civil-v1", "telecomunicacoes-v1")

# id legado → (id do domínio, chave). O texto foi conferido antes desta tabela.
PRESENT_TARGETS: dict[int, tuple[int, str]] = {
    92: (2, "bm"),
    93: (3, "ic"),
    94: (4, "dc"),
    95: (5, "cc"),
    96: (6, "dg"),
    97: (7, "dp"),
    98: (8, "cap"),
    99: (9, "dm"),
}
PRESENT_ANCHORS: dict[int, str] = {
    92: "novas formas de criar e entregar valor",
    93: "recompensa a inovação",
    94: "dados educacionais",
    95: "colaboração entre",
    96: "processos de governança",
    97: "plataformas de aprendizagem",
    98: "competências digitais",
    99: "indicadores claros",
}
# Conferidas e já corretas. A migração recusa seguir se alguma divergir.
URGENCY_EXPECTED: dict[int, tuple[int, str]] = {
    127: (1, "ds"),
    128: (2, "bm"),
    129: (3, "ic"),
    130: (4, "dc"),
    131: (5, "cc"),
    132: (6, "dg"),
    133: (7, "dp"),
    134: (8, "cap"),
    135: (9, "dm"),
}
URGENCY_ANCHORS: dict[int, str] = {
    127: "estratégia",
    128: "alcance",
    129: "experimentação",
    130: "dados",
    131: "parceir",
    132: "governança",
    133: "aprendizagem",
    134: "profission",
    135: "métricas",
}


class CatalogFixError(RuntimeError):
    """O texto ou a urgência não confere com a correção."""


def present_axis(domain_key: str) -> str:
    return f"{axis_label('SV', domain_key)} (Presente)"


def _legacy_id(item: AssessmentItem) -> int | None:
    raw = item.legacy_id_ques
    if raw is None:
        raw = (item.item_metadata or {}).get("legacy_id_ques")
    try:
        return int(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None


def _text_has(item: AssessmentItem, anchor: str) -> bool:
    return anchor.casefold() in (item.question_text or "").casefold()


def _domain_of(item: AssessmentItem) -> tuple[int | None, str]:
    meta = item.item_metadata or {}
    raw = meta.get("legacy_id_doma")
    try:
        doma = int(raw) if raw is not None else None
    except (TypeError, ValueError):
        doma = None
    return doma, str(meta.get("domain_key") or "").strip().lower()


def education_bundle_path() -> Path:
    return Path(__file__).resolve().parents[4] / "infra" / "data" / "bundles" / "educacao-v1.json.gz"


def apply_sv_domain_fix(*, dry_run: bool = False, commit: bool = True) -> dict[str, Any]:
    """Corrige 92–99 em educacao-v1. Não escreve nas outras frameworks."""
    items = AssessmentItem.query.filter_by(framework_id=EDUCATION_FRAMEWORK_ID).all()
    by_legacy = {_legacy_id(item): item for item in items if _legacy_id(item) is not None}
    _assert_texts(by_legacy)

    changed: list[dict[str, Any]] = []
    unchanged = 0
    for legacy_id, (doma, domain_key) in PRESENT_TARGETS.items():
        item = by_legacy[legacy_id]
        current_doma, current_key = _domain_of(item)
        meta = dict(item.item_metadata or {})
        axis = present_axis(domain_key)
        name = DOMAIN_NAMES_PT[domain_key]
        already = (
            current_doma == doma
            and current_key == domain_key
            and meta.get("domain_name") == name
            and item.axis == axis
        )
        if already:
            unchanged += 1
            continue
        change = {
            "legacy_id": legacy_id,
            "legacy_id_doma_antes": current_doma,
            "domain_key_antes": current_key,
            "domain_name_antes": meta.get("domain_name"),
            "axis_antes": item.axis,
            "legacy_id_doma_depois": doma,
            "domain_key_depois": domain_key,
            "axis_depois": axis,
        }
        changed.append(change)
        if dry_run:
            continue
        if "domain_correction" not in meta:
            meta["domain_correction"] = {
                "motivo": MOTIVO,
                "marca": MARK,
                "legacy_id_doma_antes": current_doma,
                "domain_key_antes": current_key,
                "domain_name_antes": meta.get("domain_name"),
                "axis_antes": item.axis,
            }
        meta["legacy_id_doma"] = doma
        meta["domain_key"] = domain_key
        meta["domain_name"] = name
        item.item_metadata = meta
        item.axis = axis

    if not dry_run and changed and commit:
        db.session.commit()
    return {
        "dry_run": dry_run,
        "changed": changed,
        "unchanged": unchanged,
        "urgency_checked": sorted(URGENCY_EXPECTED),
    }


def assert_catalog_matches() -> None:
    """Falha se 92–99 não estiverem no domínio do texto ou se a urgência tiver sido mexida."""
    items = AssessmentItem.query.filter_by(framework_id=EDUCATION_FRAMEWORK_ID).all()
    by_legacy = {_legacy_id(item): item for item in items if _legacy_id(item) is not None}
    for legacy_id, (doma, domain_key) in PRESENT_TARGETS.items():
        item = by_legacy.get(legacy_id)
        if item is None:
            raise CatalogFixError(f"Pergunta {legacy_id} ausente em {EDUCATION_FRAMEWORK_ID}.")
        current_doma, current_key = _domain_of(item)
        if current_doma != doma or current_key != domain_key or item.axis != present_axis(domain_key):
            raise CatalogFixError(
                f"Pergunta {legacy_id} ficou em {current_key}/{current_doma}, esperado {domain_key}/{doma}."
            )
        if not _text_has(item, PRESENT_ANCHORS[legacy_id]):
            raise CatalogFixError(f"Pergunta {legacy_id} não contém o texto esperado.")
    _assert_urgency(by_legacy)
    for framework_id in OTHER_FRAMEWORKS:
        foreign = {
            _legacy_id(item)
            for item in AssessmentItem.query.filter_by(framework_id=framework_id).all()
        }
        leaked = foreign.intersection(set(PRESENT_TARGETS) | set(URGENCY_EXPECTED))
        if leaked:
            raise CatalogFixError(f"{framework_id} tem perguntas que só existem na educação: {sorted(leaked)}.")


def lock_education_catalog() -> dict[str, Any]:
    """Corrige o domínio e só então refaz o pareamento. Um seed novo passa por aqui."""
    from app.services.education_pairs import apply_education_pairs

    report = apply_sv_domain_fix()
    pairs = apply_education_pairs()
    return {"domains": report, "pairs": pairs}


def patch_education_bundle(path: Path | None = None) -> int:
    """Grava o domínio certo no bundle, sem o histórico da base local."""
    bundle_path = path or education_bundle_path()
    with gzip.open(bundle_path, "rt", encoding="utf-8") as handle:
        bundle = json.load(handle)
    updated = 0
    for row in bundle.get("assessment_items") or []:
        legacy_id = row.get("legacy_id_ques")
        if legacy_id not in PRESENT_TARGETS:
            continue
        text = row.get("question_text") or ""
        anchor = PRESENT_ANCHORS[int(legacy_id)]
        if anchor.casefold() not in text.casefold():
            raise CatalogFixError(f"Bundle, pergunta {legacy_id}: texto não confere.")
        doma, domain_key = PRESENT_TARGETS[int(legacy_id)]
        meta = dict(row.get("item_metadata") or {})
        meta.pop("domain_correction", None)
        meta["legacy_id_doma"] = doma
        meta["domain_key"] = domain_key
        meta["domain_name"] = DOMAIN_NAMES_PT[domain_key]
        row["item_metadata"] = meta
        row["axis"] = present_axis(domain_key)
        updated += 1
    if updated != len(PRESENT_TARGETS):
        raise CatalogFixError(f"O bundle tem {updated} perguntas de 92–99; o esperado é {len(PRESENT_TARGETS)}.")
    payload = json.dumps(bundle, ensure_ascii=False, indent=2)
    with gzip.open(bundle_path, "wt", encoding="utf-8") as handle:
        handle.write(payload)
    return updated


def _assert_texts(by_legacy: dict[int, AssessmentItem]) -> None:
    missing = [legacy_id for legacy_id in PRESENT_TARGETS if legacy_id not in by_legacy]
    if missing:
        raise CatalogFixError(f"Perguntas ausentes em {EDUCATION_FRAMEWORK_ID}: {missing}.")
    for legacy_id, anchor in PRESENT_ANCHORS.items():
        if not _text_has(by_legacy[legacy_id], anchor):
            raise CatalogFixError(f"Pergunta {legacy_id}: o texto não contém '{anchor}'.")
    _assert_urgency(by_legacy)


def _assert_urgency(by_legacy: dict[int, AssessmentItem]) -> None:
    for legacy_id, (doma, domain_key) in URGENCY_EXPECTED.items():
        item = by_legacy.get(legacy_id)
        if item is None:
            raise CatalogFixError(f"Pergunta de urgência {legacy_id} ausente.")
        current_doma, current_key = _domain_of(item)
        if current_doma != doma or current_key != domain_key:
            raise CatalogFixError(
                f"Urgência {legacy_id} está em {current_key}/{current_doma}; a correção não segue."
            )
        anchor = URGENCY_ANCHORS[legacy_id]
        if not _text_has(item, anchor):
            raise CatalogFixError(f"Urgência {legacy_id}: o texto não contém '{anchor}'.")
