"""Snapshot versionado do legado. A aplicação lê estes arquivos, não o banco."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SNAPSHOT_DIR = Path(__file__).resolve().parent / "legacy_snapshot"

TABLES = (
    "ctdi_quest",
    "ctdi_rubricas",
    "leaf_dime",
    "leaf_doma",
    "leaf_bloc",
    "leaf_derv",
)


@lru_cache(maxsize=1)
def snapshot_available() -> bool:
    return all((SNAPSHOT_DIR / f"{name}.json").is_file() for name in TABLES)


@lru_cache(maxsize=len(TABLES))
def load_table(name: str) -> tuple[dict[str, Any], ...]:
    path = SNAPSHOT_DIR / f"{name}.json"
    if not path.is_file():
        logger.error("Snapshot legado ausente: %s", path.name)
        return tuple()
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        logger.error("Snapshot legado inválido: %s", path.name)
        return tuple()
    return tuple(dict(row) for row in rows)


def questions() -> list[dict[str, Any]]:
    return [dict(row) for row in load_table("ctdi_quest")]


def rubrics_for(ques_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    wanted = {int(item) for item in ques_ids}
    grouped: dict[int, list[dict[str, Any]]] = {}
    for row in load_table("ctdi_rubricas"):
        ques_id = int(row["id_ques"])
        if ques_id not in wanted:
            continue
        grouped.setdefault(ques_id, []).append(dict(row))
    for ques_id, rows in grouped.items():
        rows.sort(key=lambda item: int(item.get("grad_rubr") or 0))
    return grouped


def _level_key(value: Any) -> tuple[int, int]:
    if value is None:
        return (1, 0)
    return (0, int(value))


def methodology_rows(dime_ids: tuple[int, ...] | list[int]) -> list[dict[str, Any]]:
    """Mesma junção e ordem de leaf_bloc × leaf_dime × leaf_doma × leaf_derv."""
    wanted = {int(item) for item in dime_ids}
    dimensions = {int(row["id_dime"]): row for row in load_table("leaf_dime")}
    domains = {int(row["id_doma"]): row for row in load_table("leaf_doma")}
    deliverables_by_block: dict[int, list[dict[str, Any]]] = {}
    for row in load_table("leaf_derv"):
        if row.get("id_bloc") is None:
            continue
        deliverables_by_block.setdefault(int(row["id_bloc"]), []).append(row)

    joined: list[dict[str, Any]] = []
    for block in load_table("leaf_bloc"):
        id_dime = int(block["id_dime"])
        if id_dime not in wanted:
            continue
        dimension = dimensions.get(id_dime)
        domain = domains.get(int(block["id_doma"]))
        if not dimension or not domain:
            continue
        dervs = deliverables_by_block.get(int(block["id_bloc"])) or [None]
        for derv in dervs:
            item = {
                "id_dime": dimension["id_dime"],
                "name_dime": dimension.get("name_dime"),
                "desc_dime": dimension.get("desc_dime"),
                "code_dime": dimension.get("code_dime"),
                "long_description": dimension.get("long_description"),
                "id_doma": domain["id_doma"],
                "name_doma": domain.get("name_doma"),
                "desc_doma": domain.get("desc_doma"),
                "id_bloc": block["id_bloc"],
                "name_bloc": block.get("name_bloc"),
                "desc_bloc": block.get("desc_bloc"),
                "level_bloc": block.get("level_bloc"),
                "quali_bloc": block.get("quali_bloc"),
                "id_derv": None if derv is None else derv.get("id_derv"),
                "name_derv": None if derv is None else derv.get("name_derv"),
                "desc_derv": None if derv is None else derv.get("desc_derv"),
                "derv_defi": None if derv is None else derv.get("derv_defi"),
                "derv_comp": None if derv is None else derv.get("derv_comp"),
                "derv_metr": None if derv is None else derv.get("derv_metr"),
            }
            joined.append(item)

    joined.sort(
        key=lambda row: (
            int(row["id_dime"]),
            int(row["id_doma"]),
            _level_key(row.get("level_bloc")),
            int(row["id_bloc"]),
            int(row["id_derv"]) if row.get("id_derv") is not None else -1,
        )
    )
    return joined


def taxonomy_dimensions() -> list[dict[str, Any]]:
    rows = [dict(row) for row in load_table("leaf_dime")]
    rows.sort(key=lambda row: int(row["id_dime"]))
    return rows


def taxonomy_domains() -> list[dict[str, Any]]:
    rows = [dict(row) for row in load_table("leaf_doma")]
    rows.sort(key=lambda row: int(row["id_doma"]))
    return rows


def taxonomy_block_rows() -> list[dict[str, Any]]:
    deliverables_by_block: dict[int, list[dict[str, Any]]] = {}
    for row in load_table("leaf_derv"):
        if row.get("id_bloc") is None:
            continue
        deliverables_by_block.setdefault(int(row["id_bloc"]), []).append(dict(row))
    joined: list[dict[str, Any]] = []
    for block in load_table("leaf_bloc"):
        dervs = deliverables_by_block.get(int(block["id_bloc"])) or [None]
        for derv in dervs:
            joined.append(
                {
                    "id_bloc": block["id_bloc"],
                    "name_bloc": block.get("name_bloc"),
                    "desc_bloc": block.get("desc_bloc"),
                    "id_dime": block.get("id_dime"),
                    "id_doma": block.get("id_doma"),
                    "level_bloc": block.get("level_bloc"),
                    "quali_bloc": block.get("quali_bloc"),
                    "id_derv": None if derv is None else derv.get("id_derv"),
                    "name_derv": None if derv is None else derv.get("name_derv"),
                    "desc_derv": None if derv is None else derv.get("desc_derv"),
                    "derv_defi": None if derv is None else derv.get("derv_defi"),
                    "derv_comp": None if derv is None else derv.get("derv_comp"),
                    "derv_metr": None if derv is None else derv.get("derv_metr"),
                    "criteria_dod": None if derv is None else derv.get("criteria_dod"),
                }
            )
    joined.sort(
        key=lambda row: (
            int(row["id_dime"]),
            int(row["id_doma"]),
            _level_key(row.get("level_bloc")),
            int(row["id_bloc"]),
            int(row["id_derv"]) if row.get("id_derv") is not None else -1,
        )
    )
    return joined
