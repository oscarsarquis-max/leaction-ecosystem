"""Texto que o gestor lê. Sem sigla, sem prefixo de domínio, com o glossário do setor."""

from __future__ import annotations

import re
from typing import Any

_SMALL = {"e", "de", "da", "do", "das", "dos", "em", "para", "com", "a", "o", "as", "os"}
_ACRONYM = re.compile(r"\s*\([A-Za-z0-9]{1,8}\)\s*")
_PREFIX = re.compile(r"^[a-z]{1,4}\s*[·•]\s*", re.IGNORECASE)
_LETTERS = re.compile(r"[^A-Za-zÀ-ÿ]")


def plain_label(text: str | None) -> str:
    raw = _ACRONYM.sub(" ", str(text or ""))
    raw = _PREFIX.sub("", raw)
    raw = re.sub(r"\s+", " ", raw).strip(" ·")
    if not raw:
        return ""
    letters = _LETTERS.sub("", raw)
    if not letters or letters != letters.upper() or len(letters) < 4:
        return raw
    words = []
    for index, word in enumerate(raw.lower().split(" ")):
        if index and word in _SMALL:
            words.append(word)
        else:
            words.append(word[:1].upper() + word[1:])
    return " ".join(words)


def plain_pair(dimension: str | None, domain: str | None) -> str:
    left = plain_label(dimension)
    right = plain_label(domain)
    if left and right:
        return f"{left} · {right}"
    return left or right


def apply_swaps(text: str | None, glossary: dict[str, Any] | None) -> str:
    result = str(text or "")
    swaps = list((glossary or {}).get("preferred_swaps") or []) + list((glossary or {}).get("safe_swaps") or [])
    swaps.sort(key=lambda item: len(str(item.get("from") or "")), reverse=True)
    for item in swaps:
        source = str(item.get("from") or "").strip()
        target = str(item.get("to") or "").strip()
        if not source or not target:
            continue
        pattern = re.escape(source)
        if not source.lower().endswith("s"):
            pattern += "s?"

        def _swap(match: re.Match[str]) -> str:
            if match.group(0).lower().endswith("s") and not target.lower().endswith("s") and " " not in target:
                return f"{target}s"
            return target

        result = re.sub(
            rf"(?<!\w){pattern}(?!\w)",
            _swap,
            result,
            flags=re.IGNORECASE,
        )
    return result


def present_sprint(payload: dict[str, Any], glossary: dict[str, Any] | None) -> dict[str, Any]:
    """Cópia para a tela. O registro gravado não muda."""
    row = dict(payload)
    row["title"] = apply_swaps(row.get("title"), glossary)
    row["description"] = apply_swaps(row.get("description"), glossary)
    goals = dict(row.get("goals_payload") or {})
    for key in ("metodo", "name_bloc", "name_derv", "dimension_name", "domain_name"):
        if goals.get(key):
            goals[key] = apply_swaps(goals[key], glossary)
    if goals.get("dimension_name"):
        goals["dimension_name"] = plain_label(goals["dimension_name"])
    if goals.get("domain_name"):
        goals["domain_name"] = plain_label(goals["domain_name"])
    row["goals_payload"] = goals
    linkage = dict(row.get("block_linkage") or {})
    for key in ("name_bloc", "name_derv", "dimension_name", "domain_name"):
        if linkage.get(key):
            cleaned = apply_swaps(linkage[key], glossary)
            if key in {"dimension_name", "domain_name"}:
                cleaned = plain_label(cleaned)
            linkage[key] = cleaned
    row["block_linkage"] = linkage
    return row


def squad_wait_hint(count: int, days: int) -> str:
    if count <= 0:
        return "Todas com quem conduza"
    if days <= 0:
        age = "criado hoje"
    elif days == 1:
        age = "há 1 dia"
    else:
        age = f"há {days} dias"
    return f"{count} sem quem conduza, {age}"


def format_decimal(value: Any, digits: int = 1) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    text = f"{number:.{digits}f}".replace(".", ",")
    return text


def manager_sentence(text: str | None, glossary: dict[str, Any] | None = None) -> str:
    cleaned = apply_swaps(text, glossary).strip()
    if not cleaned:
        return ""
    return cleaned[:1].upper() + cleaned[1:]


def occurrence_sentence(label: str, total: int, days: int) -> str:
    folded = label.casefold()
    if "interrom" in folded:
        noun = "aula interrompida" if total == 1 else "aulas interrompidas"
    elif "substitu" in folded:
        noun = "aula substituída" if total == 1 else "aulas substituídas"
    else:
        noun = f"vez — {label}" if total == 1 else f"vezes — {label}"
    return f"{total} {noun} nos últimos {days} dias"
