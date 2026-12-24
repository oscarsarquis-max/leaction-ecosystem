"""Gaps dimensão×domínio e acoplamento a blocos/entregáveis do framework (metodologia PanelDX)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

from app.core.sector_constants import LEGACY_DOMAIN_ID_TO_KEY
from app.core.td_constants import (
    ASSESSMENT_DOMAIN_TO_TD,
    TD_GENESE_MAX_SPRINTS,
    TD_OFFICIAL_DOMAINS,
)
from app.database.models import (
    AssessmentItem,
    AssessmentResponse,
    AssessmentSubmission,
    Framework,
    FrameworkBlock,
    FrameworkDeliverable,
    FrameworkDimension,
    FrameworkDomain,
    db,
)
from app.services.td_genesis_language import (
    QUADRANT_LABELS,
    practice_phrase,
    urgency_phrase,
)
from app.services.diagnostic_scoring_service import _item_legacy_ids, _safe_float


def _map_domain_to_td(domain: FrameworkDomain | None) -> str:
    if not domain:
        return TD_OFFICIAL_DOMAINS[0]
    if domain.domain_key:
        mapped = ASSESSMENT_DOMAIN_TO_TD.get(str(domain.domain_key).lower())
        if mapped:
            return mapped
    if domain.legacy_id_doma is not None:
        canon = LEGACY_DOMAIN_ID_TO_KEY.get(int(domain.legacy_id_doma))
        if canon:
            mapped = ASSESSMENT_DOMAIN_TO_TD.get(canon)
            if mapped:
                return mapped
    name = (domain.name_doma or "").strip()
    for official in TD_OFFICIAL_DOMAINS:
        if official.lower() in name.lower() or name.lower() in official.lower():
            return official
    return TD_OFFICIAL_DOMAINS[2]  # Processos


def future_scale_is_urgency(framework_id: str | None) -> bool:
    """A escala futuro é urgência quando a rubrica F fala de prazo ou previsão.

    É a mesma leitura do Prompt 50: essas notas medem quando a prática precisa
    acontecer (0–5), e não um nível desejado de maturidade.
    """
    if not framework_id:
        return False
    from app.services.assessment_conversation_service import is_futuro_horizon_rubric

    checked = 0
    horizon = 0
    for item in AssessmentItem.query.filter_by(framework_id=framework_id).all():
        meta = item.item_metadata or {}
        if str(meta.get("prefu_ques") or "").upper() != "F":
            continue
        checked += 1
        if is_futuro_horizon_rubric("F", list(item.rubric_grades or [])):
            horizon += 1
    return checked > 0 and horizon * 2 >= checked


def compute_dimension_domain_gaps(
    submission: AssessmentSubmission,
    *,
    include_non_positive: bool = False,
) -> list[dict[str, Any]]:
    """Calcula a distância futuro − presente por par (dimensão, domínio)."""
    from app.services.education_pairs import items_for_submission, responses_for_catalog

    responses = AssessmentResponse.query.filter_by(submission_id=submission.id).all()
    if not responses:
        return []

    catalog = items_for_submission(
        submission,
        AssessmentItem.query.filter_by(framework_id=submission.framework_id).all(),
    )
    items = {item.id: item for item in catalog}
    responses = responses_for_catalog(responses, catalog)
    buckets: dict[tuple[int, int], dict[str, list[float]]] = defaultdict(
        lambda: {"p": [], "f": []}
    )

    for resp in responses:
        item = items.get(resp.assessment_item_id)
        if not item:
            continue
        id_dime, id_doma, prefu = _item_legacy_ids(item)
        if id_dime is None or id_doma is None:
            continue
        grad = _safe_float(resp.selected_value)
        if grad is None:
            continue
        key = (int(id_dime), int(id_doma))
        if prefu == "P":
            buckets[key]["p"].append(grad)
        elif prefu == "F":
            buckets[key]["f"].append(grad)

    pairs: list[dict[str, Any]] = []
    for (legacy_id_dime, legacy_id_doma), bucket in buckets.items():
        if not bucket["p"] or not bucket["f"]:
            continue
        pres = sum(bucket["p"]) / len(bucket["p"])
        fut = sum(bucket["f"]) / len(bucket["f"])
        gap = round(fut - pres, 2)
        if gap <= 0 and not include_non_positive:
            continue
        pairs.append(
            {
                "legacy_id_dime": legacy_id_dime,
                "legacy_id_doma": legacy_id_doma,
                "score_presente": round(pres, 2),
                "score_futuro": round(fut, 2),
                "gap_fp": gap,
            }
        )

    pairs.sort(key=lambda row: (-row["gap_fp"], row["legacy_id_dime"], row["legacy_id_doma"]))
    return pairs


def build_block_candidates(
    submission: AssessmentSubmission,
) -> list[dict[str, Any]]:
    """
    Uma sprint candidata por par dimensão×domínio com gap F−P positivo,
    acoplada ao bloco metodológico e entregável do framework ativo.
    """
    framework_id = submission.framework_id
    gap_pairs = compute_dimension_domain_gaps(submission)
    if not gap_pairs:
        return []

    dimensions = FrameworkDimension.query.filter_by(framework_id=framework_id).all()
    domains = FrameworkDomain.query.filter_by(framework_id=framework_id).all()
    dims_by_legacy = {
        int(d.legacy_id_dime): d for d in dimensions if d.legacy_id_dime is not None
    }
    doms_by_legacy = {
        int(d.legacy_id_doma): d for d in domains if d.legacy_id_doma is not None
    }

    blocks = (
        FrameworkBlock.query.filter_by(framework_id=framework_id)
        .order_by(
            FrameworkBlock.level_bloc.asc().nullslast(),
            FrameworkBlock.legacy_id_bloc.asc().nullslast(),
        )
        .all()
    )
    blocks_by_pair: dict[tuple[str, str], list[FrameworkBlock]] = defaultdict(list)
    for block in blocks:
        if block.dimension_id and block.domain_id:
            blocks_by_pair[(str(block.dimension_id), str(block.domain_id))].append(block)

    deliverables = FrameworkDeliverable.query.filter_by(framework_id=framework_id).all()
    derv_by_block: dict[str, list[FrameworkDeliverable]] = defaultdict(list)
    for derv in deliverables:
        derv_by_block[str(derv.block_id)].append(derv)

    candidates: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for gap_row in gap_pairs:
        dim = dims_by_legacy.get(gap_row["legacy_id_dime"])
        dom = doms_by_legacy.get(gap_row["legacy_id_doma"])
        if not dim or not dom:
            continue
        pair_key = (str(dim.id), str(dom.id))
        if pair_key in seen_pairs:
            continue
        pair_blocks = blocks_by_pair.get(pair_key) or []
        if not pair_blocks:
            continue
        seen_pairs.add(pair_key)
        block = pair_blocks[0]
        derv_list = derv_by_block.get(str(block.id)) or []
        derv = derv_list[0] if derv_list else None
        dim_num = dim.legacy_id_dime if dim.legacy_id_dime is not None else dim.display_order
        paneldx_domain = _map_domain_to_td(dom)

        candidates.append(
            {
                "framework_block_id": str(block.id),
                "framework_deliverable_id": str(derv.id) if derv else None,
                "legacy_id_bloc": block.legacy_id_bloc,
                "name_bloc": block.name_bloc,
                "desc_bloc": block.desc_bloc,
                "dimension_id": str(dim.id),
                "domain_id": str(dom.id),
                "dimension_name": dim.name_dime,
                "domain_name": dom.name_doma,
                "dimension_num": dim_num,
                "domain_key": dom.domain_key,
                "dimension_key": dim.dimension_key,
                "paneldx_domain": paneldx_domain,
                "gap_fp": gap_row["gap_fp"],
                "score_presente": gap_row["score_presente"],
                "score_futuro": gap_row["score_futuro"],
                "name_derv": derv.name_derv if derv else None,
                "derv_defi": derv.derv_defi if derv else None,
                "derv_comp": derv.derv_comp if derv else None,
                "derv_metr": derv.derv_metr if derv else None,
                "criteria_dod": dict(derv.criteria_dod or {}) if derv else {},
            }
        )

    candidates.sort(key=lambda row: (-row["gap_fp"], row["dimension_num"], row["domain_name"]))
    return candidates


DEFAULT_URGENCY_THRESHOLD = 3.0
QUADRANT_RANK = {"agir_agora": 0, "fortalecer": 1, "sustentar": 2, "acompanhar": 3}


def urgency_threshold_for(framework_id: str | None) -> float:
    if not framework_id:
        return DEFAULT_URGENCY_THRESHOLD
    framework = db.session.get(Framework, framework_id)
    raw = ((framework.rules_metadata or {}) if framework else {}).get("urgency_threshold")
    try:
        return float(raw) if raw is not None else DEFAULT_URGENCY_THRESHOLD
    except (TypeError, ValueError):
        return DEFAULT_URGENCY_THRESHOLD


def classify_quadrant(present: float, urgency: float, *, threshold: float = DEFAULT_URGENCY_THRESHOLD) -> tuple[str, str]:
    """Matriz urgência × prática. A ordem dos testes resolve o encontro das duas últimas linhas."""
    if urgency >= threshold and present < threshold:
        return "agir_agora", "A urgência é alta e a prática ainda não chegou nesse nível."
    if urgency >= threshold and present >= threshold and urgency > present:
        return "fortalecer", "A prática já existe e a urgência pede que ela avance."
    if present >= threshold and urgency <= present:
        return "sustentar", "A prática atual já cobre a urgência."
    return "acompanhar", "A urgência ainda não pede um desafio."


def sort_urgency_pairs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        rows,
        key=lambda row: (
            QUADRANT_RANK.get(row.get("quadrante"), 9),
            -(row.get("score_futuro") if row.get("score_futuro") is not None else row.get("urgencia") or 0),
            row.get("score_presente") if row.get("score_presente") is not None else row.get("presente") or 0,
            row.get("dimension_num") or 0,
            row.get("domain_name") or "",
        ),
    )


def _score(row: dict[str, Any], *keys: str) -> float:
    for key in keys:
        if row.get(key) is not None:
            return float(row[key])
    return 0.0


def _pt(value: float) -> str:
    text = f"{value:.1f}".replace(".", ",")
    return text[:-2] if text.endswith(",0") else text


def priority_reason_for(ordered: list[dict[str, Any]], index: int, *, threshold: float = DEFAULT_URGENCY_THRESHOLD) -> str:
    """Texto da posição. Sai da mesma ordem de sort_urgency_pairs, sem a IA."""
    row = ordered[index]
    rank = index + 1
    group = QUADRANT_LABELS.get(str(row.get("quadrante") or ""), "Tema")
    urgency = _score(row, "urgencia", "score_futuro")
    present = _score(row, "presente", "score_presente")
    base = f"Nº {rank} · {group}: urgência {_pt(urgency)}"
    if index == 0:
        if row.get("quadrante") == "agir_agora":
            return (
                f"{base}, a mais alta entre os temas com prática abaixo de {_pt(threshold)} "
                f"(hoje {_pt(present)})."
            )
        return f"{base} com prática {_pt(present)}."
    previous = ordered[index - 1]
    prev_group = QUADRANT_RANK.get(str(previous.get("quadrante") or ""), 9)
    this_group = QUADRANT_RANK.get(str(row.get("quadrante") or ""), 9)
    prev_urgency = _score(previous, "urgencia", "score_futuro")
    prev_present = _score(previous, "presente", "score_presente")
    if this_group != prev_group:
        return (
            f"{base} com prática {_pt(present)}. "
            f"Entra depois de {QUADRANT_LABELS.get(str(previous.get('quadrante') or ''), 'o grupo anterior')}."
        )
    if urgency < prev_urgency:
        return f"{base} com prática {_pt(present)}. Fica atrás de quem tem urgência maior."
    if urgency == prev_urgency and present < prev_present:
        return (
            f"{base} com prática {_pt(present)}. Empata em urgência com o Nº {index} "
            "e sobe por ter prática menor."
        )
    if urgency == prev_urgency and present == prev_present:
        return (
            f"{base} com prática {_pt(present)}. Empata com o Nº {index} "
            "e sobe por ser de outra dimensão."
        )
    return f"{base} com prática {_pt(present)}."


def priority_rule_summary(threshold: float = DEFAULT_URGENCY_THRESHOLD) -> str:
    mark = _pt(float(threshold))
    return (
        f"Regra da DeXter: primeiro Agir agora (urgência {mark} ou mais e prática abaixo de {mark}), depois Fortalecer; "
        "dentro do grupo, maior urgência; empate, menor prática; as 3 recomendadas em dimensões diferentes"
    )


def annotate_priority(rows: list[dict[str, Any]], *, threshold: float = DEFAULT_URGENCY_THRESHOLD) -> list[dict[str, Any]]:
    ordered = sort_urgency_pairs(rows)
    annotated = []
    for index, row in enumerate(ordered):
        copy = dict(row)
        copy["priority_rank"] = index + 1
        copy["priority_reason"] = priority_reason_for(ordered, index, threshold=threshold)
        annotated.append(copy)
    return annotated


def pick_recommended(rows: list[dict[str, Any]], *, limit: int = 3) -> list[dict[str, Any]]:
    """As primeiras de Agir agora, em dimensões diferentes quando der. O resto vem de Fortalecer."""
    agir = [row for row in rows if row.get("quadrante") == "agir_agora"]
    fortalecer = [row for row in rows if row.get("quadrante") == "fortalecer"]
    chosen: list[dict[str, Any]] = []
    used: set[str] = set()

    def dimension_of(row: dict[str, Any]) -> str:
        return str(row.get("dimension_key") or row.get("dimension_name") or "")

    for row in agir:
        if len(chosen) >= limit:
            return chosen
        dimension = dimension_of(row)
        if dimension and dimension in used:
            continue
        chosen.append(row)
        if dimension:
            used.add(dimension)
    for row in agir:
        if len(chosen) >= limit:
            return chosen
        if row in chosen:
            continue
        chosen.append(row)
    for row in fortalecer:
        if len(chosen) >= limit:
            return chosen
        chosen.append(row)
    return chosen


def _pair_record(gap_row: dict[str, Any], dim: Any, dom: Any, *, threshold: float) -> dict[str, Any]:
    present = gap_row["score_presente"]
    urgency = gap_row["score_futuro"]
    quadrant, reason = classify_quadrant(present, urgency, threshold=threshold)
    return {
        "dimension_name": dim.name_dime if dim else str(gap_row["legacy_id_dime"]),
        "domain_name": dom.name_doma if dom else str(gap_row["legacy_id_doma"]),
        "dimension_key": getattr(dim, "dimension_key", None),
        "domain_key": getattr(dom, "domain_key", None),
        "dimension_num": getattr(dim, "legacy_id_dime", None) or 0,
        "presente": present,
        "urgencia": urgency,
        "score_presente": present,
        "score_futuro": urgency,
        "quadrante": quadrant,
        "quadrante_nome": QUADRANT_LABELS.get(quadrant, quadrant),
        "motivo": reason,
        "legacy_id_dime": gap_row["legacy_id_dime"],
        "legacy_id_doma": gap_row["legacy_id_doma"],
    }


def _justifications_by_pair(submission: AssessmentSubmission, *, limit: int = 3) -> dict[tuple[int, int], list[str]]:
    from app.services.education_pairs import items_for_submission

    items = {
        item.id: item
        for item in items_for_submission(
            submission,
            AssessmentItem.query.filter_by(framework_id=submission.framework_id).all(),
        )
    }
    found: dict[tuple[int, int], list[str]] = defaultdict(list)
    for response in AssessmentResponse.query.filter_by(submission_id=submission.id).all():
        item = items.get(response.assessment_item_id)
        raw = response.raw_response if isinstance(response.raw_response, dict) else {}
        text = str(raw.get("justification") or "").strip()
        if not item or not text:
            continue
        legacy_dimension, legacy_domain, _prefu = _item_legacy_ids(item)
        if legacy_dimension is None or legacy_domain is None:
            continue
        key = (int(legacy_dimension), int(legacy_domain))
        if text in found[key] or len(found[key]) >= limit:
            continue
        found[key].append(text[:180])
    return found


def build_urgency_catalog(submission: AssessmentSubmission) -> dict[str, Any]:
    """Pares classificados. Só Agir agora e Fortalecer, com bloco, viram sprint."""
    threshold = urgency_threshold_for(submission.framework_id)
    framework_id = submission.framework_id
    dimensions = FrameworkDimension.query.filter_by(framework_id=framework_id).all()
    domains = FrameworkDomain.query.filter_by(framework_id=framework_id).all()
    dims_by_legacy = {
        int(row.legacy_id_dime): row for row in dimensions if row.legacy_id_dime is not None
    }
    doms_by_legacy = {
        int(row.legacy_id_doma): row for row in domains if row.legacy_id_doma is not None
    }
    blocks = (
        FrameworkBlock.query.filter_by(framework_id=framework_id)
        .order_by(FrameworkBlock.level_bloc.asc().nullslast(), FrameworkBlock.legacy_id_bloc.asc().nullslast())
        .all()
    )
    blocks_by_pair: dict[tuple[str, str], list[FrameworkBlock]] = defaultdict(list)
    for block in blocks:
        if block.dimension_id and block.domain_id:
            blocks_by_pair[(str(block.dimension_id), str(block.domain_id))].append(block)
    deliverables = FrameworkDeliverable.query.filter_by(framework_id=framework_id).all()
    derv_by_block: dict[str, list] = defaultdict(list)
    for deliverable in deliverables:
        derv_by_block[str(deliverable.block_id)].append(deliverable)
    voices = _justifications_by_pair(submission)
    pares: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for gap_row in compute_dimension_domain_gaps(submission, include_non_positive=True):
        dim = dims_by_legacy.get(gap_row["legacy_id_dime"])
        dom = doms_by_legacy.get(gap_row["legacy_id_doma"])
        record = _pair_record(gap_row, dim, dom, threshold=threshold)
        record["falas"] = voices.get((gap_row["legacy_id_dime"], gap_row["legacy_id_doma"]), [])
        pares.append(record)
        if not dim or not dom:
            continue
        pair_key = (str(dim.id), str(dom.id))
        if pair_key in seen or record["quadrante"] not in {"agir_agora", "fortalecer"}:
            continue
        pair_blocks = blocks_by_pair.get(pair_key) or []
        if not pair_blocks:
            continue
        seen.add(pair_key)
        block = pair_blocks[0]
        derv_list = derv_by_block.get(str(block.id)) or []
        derv = derv_list[0] if derv_list else None
        candidates.append(
            {
                "framework_block_id": str(block.id),
                "framework_deliverable_id": str(derv.id) if derv else None,
                "legacy_id_bloc": block.legacy_id_bloc,
                "name_bloc": block.name_bloc,
                "desc_bloc": block.desc_bloc,
                "dimension_id": str(dim.id),
                "domain_id": str(dom.id),
                "dimension_name": record["dimension_name"],
                "domain_name": record["domain_name"],
                "dimension_num": record["dimension_num"],
                "domain_key": record["domain_key"],
                "dimension_key": record["dimension_key"],
                "paneldx_domain": _map_domain_to_td(dom),
                "gap_fp": gap_row["gap_fp"],
                "score_presente": record["presente"],
                "score_futuro": record["urgencia"],
                "quadrante": record["quadrante"],
                "motivo": record["motivo"],
                "falas": record["falas"],
                "name_derv": derv.name_derv if derv else None,
                "derv_defi": derv.derv_defi if derv else None,
                "derv_comp": derv.derv_comp if derv else None,
                "derv_metr": derv.derv_metr if derv else None,
                "criteria_dod": dict(derv.criteria_dod or {}) if derv else {},
            }
        )
    pares = sort_urgency_pairs(pares)
    candidates = sort_urgency_pairs(candidates)
    return {
        "limiar": threshold,
        "pares": pares,
        "candidates": candidates,
        "pontos_a_sustentar": [row for row in pares if row["quadrante"] == "sustentar"],
        "sem_urgencia_agora": [row for row in pares if row["quadrante"] == "acompanhar"],
        "mensagem": (
            "A escola não indicou urgência alta em nenhum tema"
            if not candidates
            else None
        ),
    }


def sustain_points(submission: AssessmentSubmission) -> list[dict[str, Any]]:
    """Pares em que a prática atual já cobre a urgência. Não viram sprint."""
    framework_id = submission.framework_id
    dimensions = FrameworkDimension.query.filter_by(framework_id=framework_id).all()
    domains = FrameworkDomain.query.filter_by(framework_id=framework_id).all()
    dims_by_legacy = {
        int(row.legacy_id_dime): row for row in dimensions if row.legacy_id_dime is not None
    }
    doms_by_legacy = {
        int(row.legacy_id_doma): row for row in domains if row.legacy_id_doma is not None
    }
    points: list[dict[str, Any]] = []
    for gap_row in compute_dimension_domain_gaps(submission, include_non_positive=True):
        if gap_row["gap_fp"] > 0:
            continue
        dim = dims_by_legacy.get(gap_row["legacy_id_dime"])
        dom = doms_by_legacy.get(gap_row["legacy_id_doma"])
        points.append(
            {
                "dimension_name": dim.name_dime if dim else str(gap_row["legacy_id_dime"]),
                "domain_name": dom.name_doma if dom else str(gap_row["legacy_id_doma"]),
                "presente": gap_row["score_presente"],
                "urgencia": gap_row["score_futuro"],
            }
        )
    points.sort(key=lambda row: (row["dimension_name"], row["domain_name"]))
    return points


def format_block_catalog_for_prompt(
    candidates: list[dict[str, Any]],
    *,
    urgency_scale: bool = False,
    sustain: list[dict[str, Any]] | None = None,
    watch: list[dict[str, Any]] | None = None,
) -> str:
    distance_label = "quadrante" if urgency_scale else "gap F−P"
    future_label = "urgência" if urgency_scale else "futuro"
    if not candidates:
        empty = (
            "Nenhum par em Agir agora ou Fortalecer com bloco metodológico."
            if urgency_scale
            else "Nenhum par dimensão×domínio com gap F−P positivo e bloco metodológico vinculado."
        )
        lines = [empty]
    else:
        lines = [
            "CATÁLOGO DE BLOCOS (use o id_bloc exato — UUID do bloco):",
            "A prioridade é a ordem deste catálogo: dimensão e domínio do próprio framework.",
            (
                "A ordem é Agir agora, depois Fortalecer. Não invente blocos."
                if urgency_scale
                else f"No JSON, no máximo {TD_GENESE_MAX_SPRINTS} sprints, as de maior {distance_label}. Não invente blocos."
            ),
        ]
        for cand in candidates:
            if urgency_scale:
                lines.append(
                    f"id_bloc={cand['framework_block_id']} | Método: {cand['name_bloc']} | "
                    f"Dimensão: {cand['dimension_name']} | Domínio: {cand['domain_name']} | "
                    f"Quadrante: {QUADRANT_LABELS.get(cand.get('quadrante'), '')} | "
                    f"{practice_phrase(cand['score_presente'])} | {urgency_phrase(cand['score_futuro'])}"
                )
            else:
                lines.append(
                    f"id_bloc={cand['framework_block_id']} | {cand['name_bloc']} | "
                    f"Dimensão: {cand['dimension_name']} | Domínio: {cand['domain_name']} | "
                    f"presente={cand['score_presente']:.2f} | {future_label}={cand['score_futuro']:.2f} | "
                    f"{distance_label}={cand['gap_fp']:.2f}"
                )
            for voice in cand.get("falas") or []:
                lines.append(f"  fala da escola: \"{voice}\"")
            if cand.get("name_derv"):
                lines.append(f"  → Entregável: {cand['name_derv']}")
    if urgency_scale and sustain:
        lines.append("PONTOS A SUSTENTAR (não viram sprint):")
        for row in sustain:
            lines.append(f"- {row['dimension_name']} × {row['domain_name']}: {row.get('motivo')}")
    if urgency_scale and watch:
        lines.append("SEM URGÊNCIA AGORA (não viram sprint):")
        for row in watch[:12]:
            lines.append(f"- {row['dimension_name']} × {row['domain_name']}: {row.get('motivo')}")
    return "\n".join(lines)


def parse_block_id(raw: Any) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        return str(uuid.UUID(text))
    except (TypeError, ValueError):
        return None


def candidate_by_block_id(
    candidates: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    return {c["framework_block_id"]: c for c in candidates}
