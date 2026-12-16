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
    fallback = (block_name or "Desafio do diagnóstico").strip()[:255]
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


def polish_justifications(sprints: list[dict[str, Any]]) -> None:
    raw = [
        str((sprint.get("goals_payload") or {}).get("justificativa_baseada_no_relatorio") or "")
        for sprint in sprints
    ]
    cleaned = diverge_openings([strip_decimals(text) for text in raw])
    for sprint, text in zip(sprints, cleaned):
        goals = sprint.setdefault("goals_payload", {})
        goals["justificativa_baseada_no_relatorio"] = text
