"""Título e justificativa que o gestor lê. Sem chamada extra à IA."""

from __future__ import annotations

import re
from typing import Any

from app.services.sector_glossary import contains_forbidden

_DECIMAL = re.compile(r"\d+[.,]\d+")
_TITLE_LIMIT = 70

QUADRANT_LABELS = {
    "agir_agora": "Agir agora",
    "fortalecer": "Fortalecer",
    "sustentar": "Sustentar",
    "acompanhar": "Acompanhar",
}


def practice_phrase(score: float) -> str:
    if score < 1.5:
        return "a prática ainda é inicial"
    if score < 3:
        return "a prática ainda é parcial"
    if score < 4:
        return "a prática já está presente"
    return "a prática já está estabelecida"


def urgency_phrase(score: float) -> str:
    if score >= 4:
        return "a escola marcou como urgente"
    if score >= 3:
        return "a escola marcou como prioridade deste período"
    return "a escola não marcou urgência agora"


def accept_school_title(proposed: Any, block_name: str, forbidden: list[str] | None) -> str:
    """Título da IA só vale se couber em 70 caracteres e não usar termo proibido. Senão, o nome do bloco."""
    title = re.sub(
        r"\[(?:TÁTICO|TATICO|DIM[^\]]*)\]\s*",
        "",
        str(proposed or ""),
        flags=re.IGNORECASE,
    ).strip()
    fallback = (block_name or "Iniciativa do diagnóstico").strip()[:255]
    if not title or len(title) > _TITLE_LIMIT or contains_forbidden(title, forbidden):
        return fallback
    return title[:_TITLE_LIMIT]


def strip_decimals(text: str) -> str:
    cleaned = _DECIMAL.sub("", text or "")
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([,.;])", r"\1", cleaned)
    return cleaned.strip()


def diverge_openings(texts: list[str]) -> list[str]:
    """Se duas justificativas abrem com as mesmas 6 palavras, a segunda perde esse molde."""
    seen: set[tuple[str, ...]] = set()
    result: list[str] = []
    for text in texts:
        words = (text or "").split()
        if len(words) >= 6:
            key = tuple(word.lower().strip(".,;") for word in words[:6])
            if key in seen:
                words = words[6:]
                text = " ".join(words).strip()
                if text:
                    text = text[0].upper() + text[1:]
            else:
                seen.add(key)
        result.append(text)
    return result


def format_preferred_swaps(swaps: list[dict[str, Any]] | None) -> str:
    rows = [row for row in (swaps or []) if row.get("from") and row.get("to")]
    if not rows:
        return ""
    lines = [
        "VOCABULÁRIO DO GESTOR (use a forma da direita no título, na descrição, no objetivo, "
        "na justificativa, nos critérios de pronto e nas atividades):"
    ]
    lines.extend(f"- {row['from']} → {row['to']}" for row in rows)
    return "\n".join(lines)


def _apply_swap(text: str, source: str, target: str) -> tuple[str, int]:
    pattern = re.compile(rf"\b{re.escape(source)}\b", re.IGNORECASE)
    count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        found = match.group(0)
        if found[:1].isupper() and target[:1].islower():
            return target[:1].upper() + target[1:]
        return target

    return pattern.sub(replace, text), count


def apply_safe_swaps(text: str, swaps: list[dict[str, Any]] | None) -> tuple[str, int]:
    ordered = sorted(
        [row for row in (swaps or []) if row.get("from") and row.get("to")],
        key=lambda row: len(str(row["from"])),
        reverse=True,
    )
    total = 0
    current = text or ""
    for row in ordered:
        current, found = _apply_swap(current, str(row["from"]), str(row["to"]))
        total += found
    return current, total


def count_remaining_terms(text: str, terms: list[str] | None) -> dict[str, int]:
    folded = fold_for_count(text)
    found: dict[str, int] = {}
    seen: set[str] = set()
    for term in terms or []:
        token = fold_for_count(str(term)).strip()
        if not token or token in seen:
            continue
        seen.add(token)
        pattern = re.compile(rf"\b{re.escape(token)}\b")
        amount = len(pattern.findall(folded))
        if amount:
            found[str(term)] = amount
    return found


def fold_for_count(text: str) -> str:
    from app.services.sector_glossary import fold

    return fold(text)


def scrub_manager_text(sprints: list[dict[str, Any]], glossary: dict[str, Any]) -> dict[str, Any]:
    """Trocas seguras no texto que o gestor lê. O nome do método fica como está."""
    swaps = list(glossary.get("safe_swaps") or [])
    terms = list(glossary.get("manager_text_terms") or [])
    total = 0
    remaining: dict[str, int] = {}

    def rewrite(value: Any) -> Any:
        nonlocal total
        if isinstance(value, str):
            updated, found = apply_safe_swaps(value, swaps)
            total += found
            for term, amount in count_remaining_terms(updated, terms).items():
                remaining[term] = remaining.get(term, 0) + amount
            return updated
        if isinstance(value, list):
            return [rewrite(item) for item in value]
        return value

    for sprint in sprints:
        original_description = str(sprint.get("description") or "")
        sprint["title"] = rewrite(sprint.get("title") or "")
        sprint["description"] = rewrite(original_description)
        goals = sprint.setdefault("goals_payload", {})
        goals["name_sprn"] = sprint["title"]
        objetivo = str(goals.get("objetivo") or "")
        desc_sprn = str(goals.get("desc_sprn") or "")
        if not objetivo.strip() or objetivo.strip() == original_description.strip():
            goals["objetivo"] = sprint["description"]
        else:
            goals["objetivo"] = rewrite(objetivo)
        if not desc_sprn.strip() or desc_sprn.strip() in {original_description.strip(), objetivo.strip()}:
            goals["desc_sprn"] = goals["objetivo"]
        else:
            goals["desc_sprn"] = rewrite(desc_sprn)
        original_justification = str(goals.get("justificativa_baseada_no_relatorio") or "")
        original_swot = str(goals.get("swot_justification") or "")
        goals["justificativa_baseada_no_relatorio"] = rewrite(original_justification)
        if original_swot.strip() and original_swot.strip() != original_justification.strip():
            goals["swot_justification"] = rewrite(original_swot)
        elif original_swot.strip():
            goals["swot_justification"] = goals["justificativa_baseada_no_relatorio"]
        criteria = goals.get("criteria_dod") if isinstance(goals.get("criteria_dod"), dict) else {}
        if criteria:
            criteria["required"] = rewrite(list(criteria.get("required") or []))
            criteria["context_education"] = rewrite(list(criteria.get("context_education") or []))
            goals["criteria_dod"] = criteria
        goals["atividades_taticas"] = rewrite(list(goals.get("atividades_taticas") or []))
    return {"trocas": total, "sem_troca": remaining}


def polish_justifications(sprints: list[dict[str, Any]]) -> None:
    raw = [
        str((sprint.get("goals_payload") or {}).get("justificativa_baseada_no_relatorio") or "")
        for sprint in sprints
    ]
    cleaned = diverge_openings([strip_decimals(text) for text in raw])
    for sprint, text in zip(sprints, cleaned):
        goals = sprint.setdefault("goals_payload", {})
        goals["justificativa_baseada_no_relatorio"] = text
