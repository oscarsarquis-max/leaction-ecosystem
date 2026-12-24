"""Rótulos do diagnóstico em português, a partir do framework. Sem sigla na superfície."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.sector_constants import DOMAIN_NAMES_PT
from app.data.universal_quest_catalog import DIMENSION_META, DOMAIN_META
from app.database.models import FrameworkDimension, FrameworkDomain
from app.services.okr_framework_matrix import (
    DIMENSION_ORDER,
    DOMAIN_ORDER,
    FALLBACK_DIMENSION_NAMES,
    dimension_display_name,
)

_BARE_CODE = re.compile(r"^[A-Za-z]{2,3}$")


@dataclass(frozen=True)
class LabelCatalog:
    dimension_names: dict[str, str]
    domain_names: dict[str, str]
    dimension_order: dict[str, int]
    domain_order: dict[str, int]

    @classmethod
    def empty(cls) -> LabelCatalog:
        return cls({}, {}, {}, {})

    def dim_rank(self, key: str) -> tuple[int, int]:
        fallback = DIMENSION_ORDER.index(key) if key in DIMENSION_ORDER else 80
        return (self.dimension_order.get(key, 100), fallback)

    def dom_rank(self, key: str) -> tuple[int, int]:
        fallback = DOMAIN_ORDER.index(key) if key in DOMAIN_ORDER else 80
        return (self.domain_order.get(key, 100), fallback)


def catalog_for(framework_id: str | None) -> LabelCatalog:
    if not framework_id:
        return LabelCatalog.empty()
    dimensions = FrameworkDimension.query.filter_by(framework_id=framework_id).all()
    domains = FrameworkDomain.query.filter_by(framework_id=framework_id).all()
    return LabelCatalog(
        dimension_names={
            str(row.dimension_key): row.name_dime
            for row in dimensions
            if row.dimension_key
        },
        domain_names={
            str(row.domain_key): row.name_doma
            for row in domains
            if row.domain_key
        },
        dimension_order={
            str(row.dimension_key): int(row.display_order or 0)
            for row in dimensions
            if row.dimension_key
        },
        domain_order={
            str(row.domain_key): int(row.display_order or 0)
            for row in domains
            if row.domain_key
        },
    )


def dimension_label(key: str, stored_name: str | None = None) -> str:
    english = (DIMENSION_META.get(key) or {}).get("name")
    fallback = (
        FALLBACK_DIMENSION_NAMES.get(key)
        or (DIMENSION_META.get(key) or {}).get("label")
        or key
        or "Tema"
    )
    cleaned = dimension_display_name(stored_name, key) if stored_name else ""
    if not cleaned or cleaned == key or cleaned == english or _BARE_CODE.fullmatch(cleaned):
        return fallback
    return cleaned


def domain_label(key: str, stored_name: str | None = None, metadata_name: str | None = None) -> str:
    portuguese = DOMAIN_NAMES_PT.get(key) or (DOMAIN_META.get(key) or {}).get("label") or key or "Tema"
    english = (DOMAIN_META.get(key) or {}).get("name")
    candidate = (stored_name or metadata_name or "").strip()
    suffix = f" ({key})"
    if key and candidate.endswith(suffix):
        candidate = candidate[: -len(suffix)].strip()
    if not candidate or candidate == key or candidate == english or _BARE_CODE.fullmatch(candidate):
        return portuguese
    return candidate


def temporal_label(prefu: str | None, axis: str | None = None) -> str:
    if str(prefu or "").upper() == "F" or "(Futuro)" in (axis or ""):
        return "Urgência"
    return "Hoje"


def describe_item(item, catalog: LabelCatalog, glossary: dict | None = None) -> dict[str, str]:
    meta = item.item_metadata or {}
    dimension_key = str(meta.get("dimension_key") or "")
    domain_key = str(meta.get("domain_key") or "")
    prefu = str(meta.get("prefu_ques") or "")
    dimension = dimension_label(dimension_key, catalog.dimension_names.get(dimension_key))
    labels = (glossary or {}).get("domain_labels") or {}
    override = labels.get(domain_key)
    if isinstance(override, str) and override.strip():
        domain = override.strip()
    else:
        domain = domain_label(domain_key, catalog.domain_names.get(domain_key), meta.get("domain_name"))
    temporal = temporal_label(prefu, getattr(item, "axis", None))
    if not dimension_key and not domain_key:
        dimension = dimension or "Tema"
        domain = domain or "Tema"
    theme = f"{dimension} · {domain}"
    return {
        "dimension_key": dimension_key,
        "domain_key": domain_key,
        "dimension_label": dimension,
        "domain_label": domain,
        "temporal_label": temporal,
        "theme_label": theme,
        "axis_label": f"{theme} · {temporal}",
    }
