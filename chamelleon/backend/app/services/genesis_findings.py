"""Achados reais do snapshot da geração, na língua do gestor."""

from __future__ import annotations

from typing import Any

from app.services.manager_language import plain_pair


def build_genesis_findings(snapshot: dict[str, Any] | None) -> list[dict[str, str]]:
    data = snapshot or {}
    findings: list[dict[str, str]] = []
    candidates = list(data.get("block_candidates") or [])
    urgent = next((row for row in candidates if row.get("quadrante") == "agir_agora"), None)
    if urgent is None and candidates:
        urgent = candidates[0]
    if urgent:
        name = plain_pair(urgent.get("dimension_name"), urgent.get("domain_name")) or "um tema do diagnóstico"
        scale = "urgência" if data.get("escala_futuro") == "urgencia" else "ambição"
        findings.append(
            {
                "text": (
                    f"Tema mais urgente: {name} "
                    f"({_level(urgent.get('score_futuro') or urgent.get('urgencia'), scale)}, "
                    f"{_practice(urgent.get('score_presente') or urgent.get('presente'))})."
                ),
                "tone": "urgent",
            }
        )
    sustain = list(data.get("pontos_a_sustentar") or [])
    if sustain:
        sample = plain_pair(None, (sustain[0] or {}).get("domain_name"))
        extra = f" Entre eles, {sample}." if sample else ""
        findings.append(
            {
                "text": f"{len(sustain)} pontos a sustentar: a prática já cobre a urgência.{extra}",
                "tone": "ok",
            }
        )
    gemba = data.get("gemba") if isinstance(data.get("gemba"), dict) else {}
    note = str(data.get("gemba_nota") or gemba.get("resumo") or "").strip()
    if note:
        text = note if note.lower().startswith(("sem ", "gemba")) else f"Gemba: {note}."
        findings.append({"text": text, "tone": "watch"})
    return findings


def _practice(score: Any) -> str:
    value = _number(score)
    if value is None:
        return "prática ainda não medida"
    if value < 2:
        return "prática inicial"
    if value < 3:
        return "prática parcial"
    return "prática já consistente"


def _level(score: Any, word: str) -> str:
    value = _number(score)
    if value is None:
        return f"{word} ainda não medida"
    if value >= 4:
        return f"{word} alta"
    if value >= 3:
        return f"{word} média"
    return f"{word} baixa"


def _number(score: Any) -> float | None:
    if score is None or score == "":
        return None
    try:
        return float(score)
    except (TypeError, ValueError):
        return None
