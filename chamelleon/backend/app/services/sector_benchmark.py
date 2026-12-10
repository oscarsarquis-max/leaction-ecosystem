"""Referência do setor que parte da ctdi_refb e vai cedendo peso aos casos reais.

A baseline não é editada. Ajuste do sysadmin entra como linha nova.
A escola vê só agregados, e só quando há pelo menos 5 outras escolas.
"""

from __future__ import annotations

import hashlib
import json
import statistics
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import text

from app.core.dev_users import (
    DEV_LEAD_CONSTRUCAO_TENANT_ID,
    DEV_LEAD_TENANT_ID,
    DEV_TEAM_TENANT_ID,
)
from app.core.sector_constants import (
    DOMAIN_NAMES_PT,
    LEGACY_DIME_ID_TO_KEY,
    LEGACY_DOMAIN_ID_TO_KEY,
    is_canonical_education_sector,
)
from app.database.models import AssessmentSubmission, Framework, FrameworkDimension, FrameworkDomain, Tenant, db
from app.models.sector_benchmark_models import (
    BENCHMARK_MIN_N,
    DEFAULT_PRIOR_WEIGHT,
    SectorBenchmarkBaseline,
    SectorBenchmarkCell,
    SectorBenchmarkPrior,
    SectorBenchmarkSnapshot,
)
from app.services.okr_framework_matrix import DIMENSION_ORDER, DOMAIN_ORDER

DATA_DIR = Path(__file__).resolve().parents[3] / "infra" / "data" / "benchmarks"
REFB_JSON = DATA_DIR / "ctdi_refb-original.json"
MOVI_JSON = DATA_DIR / "ctdi_movi-original.json"
SHA_FILE = DATA_DIR / "SHA256SUMS"

INITIAL_LABEL = "Referencial inicial (PanelDX) — ainda não calculado com escolas reais"
DIMENSION_NAMES = {
    "SV": "Visão Compartilhada",
    "HC": "Coração e Conexão",
    "FS": "Estrutura Fluida",
    "LA": "Aprendizagem em Ação",
    "DA": "Arquitetura Digital",
}
_KEY_TO_LEGACY = {key: str(legacy) for legacy, key in LEGACY_DIME_ID_TO_KEY.items()}
_DEMO_IDS = {DEV_TEAM_TENANT_ID, DEV_LEAD_TENANT_ID, DEV_LEAD_CONSTRUCAO_TENANT_ID}

_TRIGGER_STATEMENTS = (
    """
    CREATE OR REPLACE FUNCTION refuse_sector_benchmark_baseline_write()
    RETURNS trigger AS $$
    BEGIN
      RAISE EXCEPTION 'sector_benchmark_baseline é imutável';
    END;
    $$ LANGUAGE plpgsql
    """,
    "DROP TRIGGER IF EXISTS sector_benchmark_baseline_no_update ON sector_benchmark_baseline",
    """
    CREATE TRIGGER sector_benchmark_baseline_no_update
    BEFORE UPDATE OR DELETE ON sector_benchmark_baseline
    FOR EACH ROW EXECUTE PROCEDURE refuse_sector_benchmark_baseline_write()
    """,
)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_original_refb() -> list[dict[str, Any]]:
    return json.loads(REFB_JSON.read_text(encoding="utf-8"))


def load_original_movi() -> list[dict[str, Any]]:
    return json.loads(MOVI_JSON.read_text(encoding="utf-8"))


def parse_range(raw: str) -> tuple[float, float, bool, bool]:
    text_value = (raw or "").strip()
    lower_inclusive = text_value.startswith("[")
    upper_inclusive = text_value.endswith("]")
    left, right = text_value[1:-1].split(",")
    return float(left), float(right), lower_inclusive, upper_inclusive


def midpoint(lower: float, upper: float) -> float:
    return (float(lower) + float(upper)) / 2.0


def tenant_is_demo_seed(tenant_id: uuid.UUID | str | None, name: str | None) -> bool:
    """Semente de desenvolvimento ou nome marcado como demo. Não pega empresa real."""
    try:
        parsed = tenant_id if isinstance(tenant_id, uuid.UUID) else uuid.UUID(str(tenant_id))
    except (TypeError, ValueError):
        parsed = None
    if parsed in _DEMO_IDS:
        return True
    label = name or ""
    return "(Dev)" in label or "(MVP)" in label


def mark_demo_tenants_out() -> list[str]:
    """Marca a semente fora da base. Chamado só quando a coluna acaba de nascer."""
    marked: list[str] = []
    for tenant in Tenant.query.order_by(Tenant.name.asc()).all():
        if not tenant_is_demo_seed(tenant.id, tenant.name):
            continue
        if tenant.include_in_benchmark:
            tenant.include_in_benchmark = False
            marked.append(tenant.name)
    db.session.commit()
    return marked


def ensure_benchmark_baseline() -> int:
    """Carrega as linhas originais que ainda não existem. Nunca atualiza uma linha já gravada."""
    for statement in _TRIGGER_STATEMENTS:
        db.session.execute(text(statement))
    db.session.commit()
    source_sha = file_sha256(REFB_JSON)
    existing = {row[0] for row in db.session.query(SectorBenchmarkBaseline.id_refb).all()}
    inserted = 0
    for row in load_original_refb():
        if int(row["id_refb"]) in existing:
            continue
        dimension_key = LEGACY_DIME_ID_TO_KEY.get(int(row["id_dime"]))
        domain_key = LEGACY_DOMAIN_ID_TO_KEY.get(int(row["id_doma"]))
        if not dimension_key or not domain_key:
            continue
        db.session.add(
            SectorBenchmarkBaseline(
                id_refb=int(row["id_refb"]),
                setr_refb=row["setr_refb"],
                id_dime=int(row["id_dime"]),
                id_doma=int(row["id_doma"]),
                id_movi=int(row["id_movi"]),
                grad_refb=row["grad_refb"],
                lower_bound=float(row["lower"]),
                upper_bound=float(row["upper"]),
                lower_inclusive=bool(row["lower_inclusive"]),
                upper_inclusive=bool(row["upper_inclusive"]),
                dimension_key=dimension_key,
                domain_key=domain_key,
                source_sha256=source_sha,
            )
        )
        inserted += 1
    if inserted:
        db.session.commit()
    return inserted


def summarize(values: list[float]) -> dict[str, Any]:
    sample = [float(value) for value in values]
    count = len(sample)
    if count == 0:
        return {"n": 0, "mean": None, "std": None, "p25": None, "p50": None, "p75": None}
    if count == 1:
        only = sample[0]
        return {"n": 1, "mean": only, "std": 0.0, "p25": only, "p50": only, "p75": only}
    quarters = statistics.quantiles(sample, n=4, method="inclusive")
    return {
        "n": count,
        "mean": statistics.fmean(sample),
        "std": statistics.pstdev(sample),
        "p25": quarters[0],
        "p50": quarters[1],
        "p75": quarters[2],
    }


def published_median(start: float, p50: float | None, n: int, k: int = DEFAULT_PRIOR_WEIGHT) -> float:
    """(k × ponto de partida + n × p50) / (k + n). Sem casos, fica só o ponto de partida."""
    if n <= 0 or p50 is None:
        return float(start)
    weight = int(k) if int(k) > 0 else DEFAULT_PRIOR_WEIGHT
    return (weight * float(start) + int(n) * float(p50)) / (weight + int(n))


def _same_sector(stored: str | None, asked: str | None) -> bool:
    if is_canonical_education_sector(stored) and is_canonical_education_sector(asked):
        return True
    return (stored or "").strip().casefold() == (asked or "").strip().casefold()


def cell_starts_for_sector(rows: list[dict[str, Any]], sector: str | None) -> tuple[dict[tuple[str, str], float], bool]:
    """Média dos pontos médios da célula. Setor sem linha própria usa Educação, sem copiar linhas."""
    matched = [row for row in rows if _same_sector(row.get("setr_refb"), sector)]
    fallback = False
    if not matched:
        matched = [row for row in rows if is_canonical_education_sector(row.get("setr_refb"))]
        fallback = True
    grouped: dict[tuple[str, str], list[float]] = {}
    for row in matched:
        dimension = row.get("dimension_key") or LEGACY_DIME_ID_TO_KEY.get(int(row["id_dime"]))
        domain = row.get("domain_key") or LEGACY_DOMAIN_ID_TO_KEY.get(int(row["id_doma"]))
        if not dimension or not domain:
            continue
        grouped.setdefault((dimension, domain), []).append(midpoint(row["lower"], row["upper"]))
    starts = {key: sum(values) / len(values) for key, values in grouped.items() if values}
    return starts, fallback


def dimension_start(cell_starts: dict[tuple[str, str], float], dimension_key: str) -> float | None:
    values = [value for (dimension, _domain), value in cell_starts.items() if dimension == dimension_key]
    if not values:
        return None
    return sum(values) / len(values)


def position_label(school: float | None, p25: float | None, p75: float | None) -> str | None:
    if school is None or p25 is None or p75 is None:
        return None
    if float(school) > float(p75):
        return "acima de 3 em cada 4 escolas"
    if float(school) < float(p25):
        return "abaixo de 3 em cada 4 escolas"
    return "no meio"


def reference_for_viewer(
    values_by_tenant: dict[Any, float],
    viewer_id: Any,
    school_value: float | None,
    start: float,
    k: int = DEFAULT_PRIOR_WEIGHT,
) -> dict[str, Any]:
    """Agregado para uma escola. Abaixo de 5, devolve só o referencial inicial."""
    population = [(tenant, float(value)) for tenant, value in values_by_tenant.items() if value is not None]
    viewer = str(viewer_id) if viewer_id is not None else None
    viewer_in = any(str(tenant) == viewer for tenant, _value in population)
    if viewer_in:
        series = [value for tenant, value in population if str(tenant) != viewer]
    else:
        series = [value for _tenant, value in population]
    count = len(series)
    if count < BENCHMARK_MIN_N:
        return {
            "kind": "inicial",
            "n": len(population),
            "value": float(start),
            "label": INITIAL_LABEL,
            "formation": f"em formação — {len(population)} de {BENCHMARK_MIN_N} escolas",
            "p25": None,
            "p50": None,
            "p75": None,
            "published_median": None,
            "position": None,
        }
    stats = summarize(series)
    median = published_median(start, stats["p50"], count, k)
    return {
        "kind": "setor",
        "n": count,
        "value": median,
        "label": f"Escolas do setor ({count})",
        "formation": None,
        "p25": stats["p25"],
        "p50": stats["p50"],
        "p75": stats["p75"],
        "published_median": median,
        "position": position_label(school_value, stats["p25"], stats["p75"]),
    }


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def dimension_value(pdim_pres: dict | None, dimension_key: str) -> float | None:
    if not isinstance(pdim_pres, dict):
        return None
    legacy = _KEY_TO_LEGACY.get(dimension_key)
    raw = pdim_pres.get(legacy) if legacy else None
    if raw is None:
        raw = pdim_pres.get(dimension_key)
    return _num(raw)


def eligible_latest_submissions(framework_id: str) -> list[AssessmentSubmission]:
    """Última rodada concluída de cada empresa que entra na base, só deste framework."""
    tenant_ids = [
        row[0]
        for row in db.session.query(Tenant.id).filter(Tenant.include_in_benchmark.is_(True)).all()
    ]
    if not tenant_ids:
        return []
    rows = (
        AssessmentSubmission.query.filter(
            AssessmentSubmission.tenant_id.in_(tenant_ids),
            AssessmentSubmission.status == "completed",
        )
        .order_by(AssessmentSubmission.created_at.desc(), AssessmentSubmission.id.desc())
        .all()
    )
    latest: dict[Any, AssessmentSubmission] = {}
    for row in rows:
        if row.tenant_id not in latest:
            latest[row.tenant_id] = row
    return [row for row in latest.values() if row.framework_id == framework_id]


def _baseline_rows() -> list[SectorBenchmarkBaseline]:
    return SectorBenchmarkBaseline.query.order_by(SectorBenchmarkBaseline.id_refb.asc()).all()


def _starts_for_framework(framework: Framework | None) -> tuple[dict[tuple[str, str], float], bool]:
    rows = [
        {
            "setr_refb": row.setr_refb,
            "dimension_key": row.dimension_key,
            "domain_key": row.domain_key,
            "lower": row.lower_bound,
            "upper": row.upper_bound,
        }
        for row in _baseline_rows()
    ]
    sector = framework.industry if framework is not None else None
    return cell_starts_for_sector(rows, sector)


def _latest_prior(framework_id: str, dimension_key: str, domain_key: str | None) -> SectorBenchmarkPrior | None:
    query = SectorBenchmarkPrior.query.filter_by(framework_id=framework_id, dimension_key=dimension_key)
    if domain_key is None:
        query = query.filter(SectorBenchmarkPrior.domain_key.is_(None))
    else:
        query = query.filter(SectorBenchmarkPrior.domain_key == domain_key)
    return query.order_by(SectorBenchmarkPrior.created_at.desc(), SectorBenchmarkPrior.id.desc()).first()


def _start_and_weight(
    framework_id: str,
    dimension_key: str,
    domain_key: str | None,
    baseline_start: float,
) -> tuple[float, int, bool]:
    prior = _latest_prior(framework_id, dimension_key, domain_key)
    if prior is None:
        return baseline_start, DEFAULT_PRIOR_WEIGHT, False
    start = midpoint(prior.low, prior.high)
    weight = int(prior.weight_k or DEFAULT_PRIOR_WEIGHT)
    used = abs(start - float(baseline_start)) > 1e-9 or weight != DEFAULT_PRIOR_WEIGHT
    return start, weight, used


def _populations(submissions: list[AssessmentSubmission]) -> tuple[dict[str, dict], dict[tuple[str, str], dict]]:
    from app.services.okr_maturity import cell_scores_for_submission

    dimensions: dict[str, dict] = {key: {} for key in DIMENSION_ORDER}
    cells: dict[tuple[str, str], dict] = {}
    for submission in submissions:
        for key in DIMENSION_ORDER:
            value = dimension_value(submission.pdim_pres, key)
            if value is not None:
                dimensions[key][submission.tenant_id] = value
        for cell in cell_scores_for_submission(submission):
            present = _num(cell.get("pres"))
            dimension = cell.get("dimension_key")
            domain = cell.get("domain_key")
            if present is None or not dimension or not domain:
                continue
            cells.setdefault((dimension, domain), {})[submission.tenant_id] = present
    return dimensions, cells


def _own_scores(tenant_id: uuid.UUID, framework_id: str) -> tuple[dict[str, float], dict[tuple[str, str], float]]:
    from app.services.okr_maturity import cell_scores_for_submission

    submission = (
        AssessmentSubmission.query.filter_by(tenant_id=tenant_id, framework_id=framework_id, status="completed")
        .order_by(AssessmentSubmission.created_at.desc(), AssessmentSubmission.id.desc())
        .first()
    )
    dimensions: dict[str, float] = {}
    cells: dict[tuple[str, str], float] = {}
    if submission is None:
        return dimensions, cells
    for key in DIMENSION_ORDER:
        value = dimension_value(submission.pdim_pres, key)
        if value is not None:
            dimensions[key] = value
    for cell in cell_scores_for_submission(submission):
        present = _num(cell.get("pres"))
        if present is None or not cell.get("dimension_key") or not cell.get("domain_key"):
            continue
        cells[(cell["dimension_key"], cell["domain_key"])] = present
    return dimensions, cells


def company_reference_map(tenant_id: uuid.UUID) -> dict[str, dict[str, Any]]:
    """Mapa dimensão|domínio para a escola. Não inclui nota de outra empresa."""
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    if framework is None:
        return {}
    cell_starts, _fallback = _starts_for_framework(framework)
    submissions = eligible_latest_submissions(framework.id)
    populations, cell_populations = _populations(submissions)
    own_dimensions, own_cells = _own_scores(tenant_id, framework.id)
    payload: dict[str, dict[str, Any]] = {}
    for dimension in DIMENSION_ORDER:
        baseline = dimension_start(cell_starts, dimension)
        if baseline is None:
            continue
        start, weight, _used = _start_and_weight(framework.id, dimension, None, baseline)
        payload[f"{dimension}|"] = reference_for_viewer(
            populations.get(dimension, {}),
            tenant_id,
            own_dimensions.get(dimension),
            start,
            weight,
        )
        for domain in DOMAIN_ORDER:
            cell_baseline = cell_starts.get((dimension, domain))
            if cell_baseline is None:
                continue
            cell_start, cell_weight, _cell_used = _start_and_weight(
                framework.id, dimension, domain, cell_baseline
            )
            payload[f"{dimension}|{domain}"] = reference_for_viewer(
                cell_populations.get((dimension, domain), {}),
                tenant_id,
                own_cells.get((dimension, domain)),
                cell_start,
                cell_weight,
            )
    return payload


def attach_dimension_sectors(tenant_id: uuid.UUID, dimensions: list[dict[str, Any]]) -> None:
    mapping = company_reference_map(tenant_id)
    for item in dimensions:
        item["sector"] = mapping.get(f"{item.get('key')}|")


def recalculate_framework(framework_id: str, trigger: str = "manual", *, commit: bool = True) -> dict[str, Any]:
    started = time.perf_counter()
    framework = db.session.get(Framework, framework_id)
    if framework is None:
        raise ValueError("Framework não encontrado.")
    if trigger not in ("rodada_concluida", "manual"):
        raise ValueError("Gatilho inválido.")
    cell_starts, fallback = _starts_for_framework(framework)
    submissions = eligible_latest_submissions(framework_id)
    populations, cell_populations = _populations(submissions)
    snapshot = SectorBenchmarkSnapshot(
        framework_id=framework_id,
        computed_at=datetime.now(timezone.utc),
        n_companies=len(submissions),
        trigger=trigger,
    )
    db.session.add(snapshot)
    db.session.flush()
    for dimension in DIMENSION_ORDER:
        baseline = dimension_start(cell_starts, dimension)
        if baseline is None:
            continue
        start, weight, used = _start_and_weight(framework_id, dimension, None, baseline)
        stats = summarize(list(populations.get(dimension, {}).values()))
        db.session.add(
            SectorBenchmarkCell(
                snapshot_id=snapshot.id,
                dimension_key=dimension,
                domain_key=None,
                n=stats["n"],
                mean=stats["mean"],
                std=stats["std"],
                p25=stats["p25"],
                p50=stats["p50"],
                p75=stats["p75"],
                prior_used=used,
                published_median=published_median(start, stats["p50"], stats["n"], weight),
            )
        )
        for domain in DOMAIN_ORDER:
            cell_baseline = cell_starts.get((dimension, domain))
            if cell_baseline is None:
                continue
            cell_start, cell_weight, cell_used = _start_and_weight(framework_id, dimension, domain, cell_baseline)
            cell_stats = summarize(list(cell_populations.get((dimension, domain), {}).values()))
            db.session.add(
                SectorBenchmarkCell(
                    snapshot_id=snapshot.id,
                    dimension_key=dimension,
                    domain_key=domain,
                    n=cell_stats["n"],
                    mean=cell_stats["mean"],
                    std=cell_stats["std"],
                    p25=cell_stats["p25"],
                    p50=cell_stats["p50"],
                    p75=cell_stats["p75"],
                    prior_used=cell_used,
                    published_median=published_median(cell_start, cell_stats["p50"], cell_stats["n"], cell_weight),
                )
            )
    if commit:
        db.session.commit()
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
    return {
        "snapshot_id": str(snapshot.id),
        "framework_id": framework_id,
        "n_companies": len(submissions),
        "trigger": trigger,
        "fallback_education": fallback,
        "elapsed_ms": elapsed_ms,
    }


def _baseline_detail(row: SectorBenchmarkBaseline, movements: dict[int, dict[str, Any]]) -> dict[str, Any]:
    movement = movements.get(int(row.id_movi), {})
    return {
        "id_refb": row.id_refb,
        "setr_refb": row.setr_refb,
        "id_movi": row.id_movi,
        "movement_name": movement.get("name_movi"),
        "movement_interval": movement.get("intv_movi"),
        "grad_refb": row.grad_refb,
        "lower": row.lower_bound,
        "upper": row.upper_bound,
        "midpoint": midpoint(row.lower_bound, row.upper_bound),
    }


def _prior_detail(prior: SectorBenchmarkPrior | None) -> dict[str, Any] | None:
    if prior is None:
        return None
    return {
        "id": str(prior.id),
        "low": prior.low,
        "high": prior.high,
        "weight_k": prior.weight_k,
        "note": prior.note,
        "created_at": prior.created_at.isoformat() if prior.created_at else None,
    }


def _cell_payload(row: SectorBenchmarkCell | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "n": row.n,
        "mean": row.mean,
        "std": row.std,
        "p25": row.p25,
        "p50": row.p50,
        "p75": row.p75,
        "prior_used": bool(row.prior_used),
        "published_median": row.published_median,
    }


def sector_benchmark_view(framework_id: str) -> dict[str, Any]:
    framework = db.session.get(Framework, framework_id)
    if framework is None:
        raise ValueError("Framework não encontrado.")
    movements = {int(row["id_movi"]): row for row in load_original_movi()}
    names = {
        row.dimension_key: row.name_dime
        for row in FrameworkDimension.query.filter_by(framework_id=framework_id).all()
        if row.dimension_key
    }
    domain_names = {
        row.domain_key: row.name_doma
        for row in FrameworkDomain.query.filter_by(framework_id=framework_id).all()
        if row.domain_key
    }
    baselines = _baseline_rows()
    by_cell: dict[tuple[str, str], list[SectorBenchmarkBaseline]] = {}
    for row in baselines:
        by_cell.setdefault((row.dimension_key, row.domain_key), []).append(row)
    cell_starts, fallback = _starts_for_framework(framework)
    snapshot = (
        SectorBenchmarkSnapshot.query.filter_by(framework_id=framework_id)
        .order_by(SectorBenchmarkSnapshot.computed_at.desc(), SectorBenchmarkSnapshot.id.desc())
        .first()
    )
    stored: dict[tuple[str, str | None], SectorBenchmarkCell] = {}
    if snapshot is not None:
        for row in SectorBenchmarkCell.query.filter_by(snapshot_id=snapshot.id).all():
            stored[(row.dimension_key, row.domain_key)] = row
    dimensions = []
    for dimension in DIMENSION_ORDER:
        baseline = dimension_start(cell_starts, dimension)
        if baseline is None:
            continue
        start, weight, used = _start_and_weight(framework_id, dimension, None, baseline)
        cells = []
        for domain in DOMAIN_ORDER:
            rows = by_cell.get((dimension, domain), [])
            if not rows:
                continue
            cell_baseline = cell_starts.get((dimension, domain))
            cell_start, cell_weight, cell_used = _start_and_weight(
                framework_id, dimension, domain, cell_baseline if cell_baseline is not None else baseline
            )
            cells.append(
                {
                    "dimension_key": dimension,
                    "domain_key": domain,
                    "domain_name": domain_names.get(domain) or DOMAIN_NAMES_PT.get(domain) or domain,
                    "baseline": _baseline_detail(rows[0], movements) if len(rows) == 1 else None,
                    "baseline_rows": len(rows),
                    "baseline_midpoint": cell_baseline,
                    "start": cell_start,
                    "weight_k": cell_weight,
                    "prior": _prior_detail(_latest_prior(framework_id, dimension, domain)),
                    "prior_would_apply": cell_used,
                    "stats": _cell_payload(stored.get((dimension, domain))),
                }
            )
        dimensions.append(
            {
                "dimension_key": dimension,
                "name": names.get(dimension) or DIMENSION_NAMES.get(dimension) or dimension,
                "baseline_midpoint": baseline,
                "start": start,
                "weight_k": weight,
                "prior": _prior_detail(_latest_prior(framework_id, dimension, None)),
                "prior_would_apply": used,
                "stats": _cell_payload(stored.get((dimension, None))),
                "cells": cells,
            }
        )
    frameworks = [
        {"id": row.id, "name": row.name, "industry": row.industry}
        for row in Framework.query.order_by(Framework.name.asc()).all()
    ]
    return {
        "framework_id": framework.id,
        "framework_name": framework.name,
        "industry": framework.industry,
        "fallback_education": fallback,
        "baseline_rows": len(baselines),
        "baseline_sector": "Educação",
        "movements": [
            {
                "id_movi": row["id_movi"],
                "name": row["name_movi"],
                "description": row["desc_movi"],
                "interval": row["intv_movi"],
            }
            for row in load_original_movi()
        ],
        "frameworks": frameworks,
        "snapshot": None
        if snapshot is None
        else {
            "id": str(snapshot.id),
            "computed_at": snapshot.computed_at.isoformat() if snapshot.computed_at else None,
            "n_companies": snapshot.n_companies,
            "trigger": snapshot.trigger,
        },
        "dimensions": dimensions,
    }


def add_prior(
    framework_id: str,
    dimension_key: str,
    domain_key: str | None,
    low: float,
    high: float,
    weight_k: int,
    note: str | None,
    created_by: uuid.UUID | None,
) -> dict[str, Any]:
    if dimension_key not in DIMENSION_ORDER:
        raise ValueError("Dimensão desconhecida.")
    if domain_key is not None and domain_key not in DOMAIN_ORDER:
        raise ValueError("Domínio desconhecido.")
    if float(low) > float(high):
        raise ValueError("O piso não pode ficar acima do teto.")
    weight = int(weight_k)
    if weight <= 0:
        raise ValueError("O peso precisa ser maior que zero.")
    framework = db.session.get(Framework, framework_id)
    if framework is None:
        raise ValueError("Framework não encontrado.")
    prior = SectorBenchmarkPrior(
        framework_id=framework_id,
        dimension_key=dimension_key,
        domain_key=domain_key,
        low=float(low),
        high=float(high),
        weight_k=weight,
        note=(note or "").strip() or None,
        created_by=created_by,
    )
    db.session.add(prior)
    db.session.commit()
    return {"id": str(prior.id)}


def restore_prior(
    framework_id: str,
    dimension_key: str,
    domain_key: str | None,
    created_by: uuid.UUID | None,
) -> dict[str, Any]:
    """Nova linha apontando para a baseline. Não edita a linha original."""
    framework = db.session.get(Framework, framework_id)
    if framework is None:
        raise ValueError("Framework não encontrado.")
    cell_starts, _fallback = _starts_for_framework(framework)
    if domain_key is None:
        start = dimension_start(cell_starts, dimension_key)
        if start is None:
            raise ValueError("Esta dimensão não tem baseline.")
        return add_prior(
            framework_id,
            dimension_key,
            None,
            start,
            start,
            DEFAULT_PRIOR_WEIGHT,
            "Voltar ao original",
            created_by,
        )
    rows = [
        row
        for row in _baseline_rows()
        if row.dimension_key == dimension_key and row.domain_key == domain_key
    ]
    if len(rows) == 1:
        low, high = rows[0].lower_bound, rows[0].upper_bound
    else:
        start = cell_starts.get((dimension_key, domain_key))
        if start is None:
            raise ValueError("Esta célula não tem baseline.")
        low = high = start
    return add_prior(
        framework_id,
        dimension_key,
        domain_key,
        low,
        high,
        DEFAULT_PRIOR_WEIGHT,
        "Voltar ao original",
        created_by,
    )


def set_include_in_benchmark(tenant_id: uuid.UUID, include: bool) -> dict[str, Any]:
    tenant = db.session.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError("Empresa não encontrada.")
    tenant.include_in_benchmark = bool(include)
    db.session.commit()
    return {"tenant_id": str(tenant.id), "include_in_benchmark": bool(tenant.include_in_benchmark)}
