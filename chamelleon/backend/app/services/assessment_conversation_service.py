"""Entrevista do diagnóstico. A DeXter conduz; a nota de cada pergunta continua individual."""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from flask import g

from app.agents import mark_fallback, run_agent
from app.database.models import AssessmentItem, AssessmentResponse, Framework, db
from app.services.assessment_language import catalog_for, describe_item
from app.services.assessment_service import AssessmentService
from app.services.manager_language import apply_swaps
from app.services.sector_glossary import glossary_for_framework

logger = logging.getLogger(__name__)

OPENING = (
    "Vou te fazer algumas perguntas sobre a escola. "
    "Responda com as suas palavras, falando ou escrevendo."
)
URGENCY_QUESTION = "Isso é urgente para a escola nos próximos meses? Já tem prazo ou verba?"
MARK_INFERRED = "inferida"
MARK_CONFIRMED = "confirmada"
MARK_MANUAL = "manual"

_FUTURO_NEG_QUALI = re.compile(
    r"(sem\s+verba|sem\s+previs[aã]o|sem\s+recurso|n[aã]o\s+dispon[ií]vel|n[aã]o\s+tem\s+recurso|"
    r"n[aã]o\s+est[aá]\s+no\s+(horizonte|planejamento)|fora\s+do\s+alcance|indispon[ií]vel|"
    r"invi[aá]vel|imposs[ií]vel|falta\s+de\s+verba|n[aã]o\s+or[cç]amentad|n[aã]o\s+previst|"
    r"investimento\s+n[aã]o\s+dispon)",
    re.IGNORECASE,
)
_FUTURO_POS_QUALI = re.compile(
    r"(or[cç]amentad|totalmente\s+previst|investimento\s+(confirmado|aprovado)|"
    r"pr[oó]xim[oa]s?\s+90\s+dias|ado[cç][aã]o\s+imediata|prioridade\s+total|curto\s+prazo\s+\(t\))",
    re.IGNORECASE,
)
_FUTURO_RAPIDA = re.compile(
    r"(or[cç]amentad|90\s+dias|imediata|curto\s+prazo\s+\(t\))",
    re.IGNORECASE,
)
_COMMAND = {
    "parar": re.compile(r"^(por favor,? )?(parar por hoje|parar|chega por hoje|paro por hoje)$"),
    "pular": re.compile(r"^(por favor,? )?(pular este tema|pular|pula este tema|pula)$"),
    "voltar": re.compile(r"^(por favor,? )?(voltar ao tema anterior|voltar ao tema|voltar|volta)$"),
    "confere": re.compile(r"^(sim,? )?(confere|confiro|esta certo|está certo|pode confirmar)$"),
}


def is_futuro_horizon_rubric(prefu: str | None, rubric_grades: list[dict[str, Any]] | None) -> bool:
    if str(prefu or "").upper() != "F":
        return False
    blob = " ".join(
        f"{grade.get('label', '')} {grade.get('description', '')}"
        for grade in (rubric_grades or [])
    ).lower()
    return "prazo" in blob or "previsão" in blob or "previsao" in blob


def futuro_coherence_issue(
    *,
    grade: int | None,
    justification: str | None,
    prefu: str | None,
    rubric_grades: list[dict[str, Any]] | None,
    question_label: str = "",
) -> str | None:
    """Mesma regra do PanelDX: regex na justificativa, sem segunda chamada de modelo."""
    if not is_futuro_horizon_rubric(prefu, rubric_grades):
        return None
    if grade is None or not (justification or "").strip():
        return None
    try:
        score = int(grade)
    except (TypeError, ValueError):
        return None

    text = justification.lower()
    has_neg = bool(_FUTURO_NEG_QUALI.search(text))
    has_pos = bool(_FUTURO_POS_QUALI.search(text))
    labels = {
        int(item["grade"]): item.get("label") or f"Nível {item['grade']}"
        for item in (rubric_grades or [])
        if item.get("grade") is not None
    }
    rub_label = labels.get(score, str(score))
    who = question_label or "esta pergunta"

    if score >= 3 and has_neg and not has_pos:
        return (
            f"{who}: nota {score} ({rub_label}) indica adoção prevista ou orçada, "
            "mas a justificativa nega verba ou previsão."
        )
    if score == 0 and has_pos and not has_neg:
        return (
            f"{who}: nota 0 (sem previsão) conflita com a justificativa, "
            "que indica adoção prevista ou orçada."
        )
    if score <= 2 and has_pos and _FUTURO_RAPIDA.search(text):
        return (
            f"{who}: nota {score} ({rub_label}) é horizonte longo ou parcial, "
            "mas a justificativa descreve adoção rápida ou orçada."
        )
    return None


def interpret_command(message: str) -> str | None:
    text = re.sub(r"\s+", " ", (message or "").strip().lower()).strip(" .!?")
    if not text or len(text) > 40:
        return None
    if "não" in text or "nao" in text:
        return None
    for name, pattern in _COMMAND.items():
        if pattern.fullmatch(text):
            return name
    return None


def _theme_of(item: AssessmentItem) -> tuple[str, str]:
    meta = item.item_metadata or {}
    return (str(meta.get("dimension_key") or ""), str(meta.get("domain_key") or ""))


def _is_future(item: AssessmentItem) -> bool:
    meta = getattr(item, "item_metadata", None) or {}
    if str(meta.get("prefu_ques") or "").upper() == "F":
        return True
    return "(Futuro)" in (getattr(item, "axis", None) or "")


def _grades_of(item: AssessmentItem) -> list[dict[str, Any]]:
    if item.rubric_grades:
        return list(item.rubric_grades)
    grades: list[dict[str, Any]] = []
    for index, option in enumerate(item.options or []):
        raw = option.get("grad_rubr", option.get("weight", index))
        try:
            grade = int(raw)
        except (TypeError, ValueError):
            grade = index
        grades.append(
            {
                "grade": grade,
                "label": option.get("label_rubr") or option.get("label") or option.get("text") or "",
                "description": option.get("desc_rubr") or option.get("description") or "",
            }
        )
    return grades


def _grade_label(item: AssessmentItem, grade: int | None) -> str | None:
    if grade is None:
        return None
    for entry in _grades_of(item):
        try:
            if int(entry.get("grade")) == int(grade):
                return str(entry.get("label") or "")
        except (TypeError, ValueError):
            continue
    return None


def _option_index_for_grade(item: AssessmentItem, grade: int) -> int | None:
    grades = _grades_of(item)
    for index, entry in enumerate(grades):
        if int(entry.get("grade", -1)) == grade:
            return index
    options = item.options or []
    if 0 <= grade < len(options):
        return grade
    return None


def _norm(text: str) -> str:
    cleaned = (text or "").replace("“", '"').replace("”", '"').replace("’", "'")
    cleaned = cleaned.strip().strip('"').strip("'")
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def speech_excerpt_ok(justification: str, message: str) -> bool:
    excerpt = _norm(justification)
    if len(excerpt) < 8:
        return False
    return excerpt in _norm(message)


def _remember_utterance(state: dict[str, Any], theme_key: str, speech: str) -> None:
    text = (speech or "").strip()
    if not text or not theme_key or interpret_command(text):
        return
    spoken = dict(state.get("utterances") or {})
    bucket = [str(line) for line in (spoken.get(theme_key) or []) if str(line).strip()]
    if not bucket or bucket[-1] != text:
        bucket.append(text)
    spoken[theme_key] = bucket
    state["utterances"] = spoken


def _theme_corpus(state: dict[str, Any], theme_key: str) -> str:
    lines = (state.get("utterances") or {}).get(theme_key) or []
    return "\n".join(str(line) for line in lines if str(line).strip())


def _compact_subject(info: dict[str, str], item: AssessmentItem) -> str:
    name = (info.get("domain_label") or "Tema").strip()
    pretty = name[:1].upper() + name[1:].lower() if name else "Tema"
    when = "urgência" if _is_future(item) else "hoje"
    return f"{pretty} {when}"


def _soften(text: str) -> str:
    cleaned = re.sub(r"\bTD\b", "tecnologia", text or "")
    cleaned = re.sub(r"\borganiza[cç][aã]o\b", "escola", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bcolaboradores\b", "equipe", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def _extract_payload(text: str) -> dict[str, Any]:
    cleaned = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL | re.IGNORECASE)
    if fenced:
        cleaned = fenced.group(1)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            return json.loads(cleaned[start : end + 1])
        return {"reply": text, "proposals": []}


def _blank_script() -> dict[str, Any]:
    return {
        "started": False,
        "paused": False,
        "awaiting_confirm": False,
        "current": None,
        "skipped": [],
        "confirmed": [],
        "visited": [],
        "last_question": None,
        "utterances": {},
    }


class AssessmentConversationService:
    def __init__(self) -> None:
        self.assessment = AssessmentService()

    def coverage(self, submission_id, items: list[AssessmentItem]) -> dict[str, Any]:
        answered_ids = {
            row.assessment_item_id
            for row in AssessmentResponse.query.filter_by(submission_id=submission_id).all()
        }
        pending = [item for item in items if item.id not in answered_ids]
        themes: dict[str, dict[str, Any]] = {}
        for item in items:
            dimension_key, domain_key = _theme_of(item)
            key = f"{dimension_key}|{domain_key}"
            bucket = themes.setdefault(
                key,
                {
                    "dimension_key": dimension_key,
                    "domain_key": domain_key,
                    "answered": 0,
                    "total": 0,
                },
            )
            bucket["total"] += 1
            if item.id in answered_ids:
                bucket["answered"] += 1
        return {
            "answered": len(items) - len(pending),
            "total": len(items),
            "pending_ids": [str(item.id) for item in pending],
            "themes": list(themes.values()),
        }

    def handle_message(
        self,
        *,
        message: str,
        history: list[dict[str, Any]] | None = None,
        dimension_key: str | None = None,
        domain_key: str | None = None,
    ) -> dict[str, Any]:
        user_uuid = self.assessment._as_uuid(g.user_id, "user_id")
        tenant_id = g.tenant_id
        framework_id = self.assessment._cycle_framework_id(user_uuid)
        submission = self.assessment._get_or_create_draft_submission(
            user_uuid, tenant_id, framework_id
        )
        from app.services.education_pairs import items_for_submission

        items = items_for_submission(
            submission,
            AssessmentItem.query.filter_by(framework_id=framework_id)
            .order_by(AssessmentItem.axis.asc(), AssessmentItem.legacy_id_ques.asc())
            .all(),
        )
        catalog = catalog_for(framework_id)
        framework = db.session.get(Framework, framework_id)
        glossary = glossary_for_framework(framework)
        self._glossary = glossary
        themes = self._ordered_themes(items, catalog, glossary)
        state = dict(submission.conversation_script or _blank_script())
        for key in ("skipped", "confirmed", "visited"):
            state[key] = list(state.get(key) or [])
        history = history or []
        speech = message or ""
        command = interpret_command(speech)
        previously_started = bool(state.get("started"))
        state["started"] = True
        choosing = bool(dimension_key or domain_key)

        if choosing:
            chosen = self._find_theme(themes, dimension_key, domain_key)
            if chosen is not None:
                state["current"] = chosen["key"]
                state["paused"] = False
                state["awaiting_confirm"] = False
                state["skipped"] = [key for key in state["skipped"] if key != chosen["key"]]
                state["last_question"] = None
                speech = ""
                command = None

        if command == "parar":
            state["paused"] = True
            theme = self._find_theme_by_key(themes, state.get("current"))
            label = theme["label"] if theme else "o tema em que paramos"
            return self._finish(
                submission,
                state,
                themes,
                items,
                reply=f"Paramos por hoje. Quando você voltar, seguimos de {label}.",
                updated=[],
                rejected=[],
                focus_item_id=None,
                catalog=catalog,
            )

        if command == "voltar":
            visited = list(state["visited"])
            if len(visited) >= 2:
                visited.pop()
                state["current"] = visited[-1]
            elif visited:
                state["current"] = visited[-1]
            state["visited"] = visited
            if state.get("current") in state["skipped"]:
                state["skipped"] = [key for key in state["skipped"] if key != state["current"]]
            state["paused"] = False
            state["awaiting_confirm"] = False
            state["last_question"] = None
            speech = ""

        if command == "pular":
            current_key = state.get("current")
            if current_key and current_key not in state["skipped"]:
                state["skipped"].append(current_key)
            state["current"] = None
            state["paused"] = False
            state["awaiting_confirm"] = False
            state["last_question"] = None
            speech = ""

        if command == "confere":
            theme = self._find_theme_by_key(themes, state.get("current"))
            answered_ids = self._answered_ids(submission.id)
            if theme is not None and not self._pending(theme, answered_ids):
                self._confirm_theme(submission, theme)
                if theme["key"] not in state["confirmed"]:
                    state["confirmed"].append(theme["key"])
                state["awaiting_confirm"] = False
                state["paused"] = False
                state["current"] = None
                state["last_question"] = None
                speech = ""
            else:
                speech = ""

        answered_ids = self._answered_ids(submission.id)
        theme = self._find_theme_by_key(themes, state.get("current"))
        if theme is None or (command == "pular"):
            theme = self._next_pending(themes, state, answered_ids)
            state["current"] = theme["key"] if theme else None
        if theme is not None and (not state["visited"] or state["visited"][-1] != theme["key"]):
            state["visited"].append(theme["key"])
        if theme is not None and command is None and speech.strip():
            _remember_utterance(state, theme["key"], speech)

        if theme is None:
            return self._finish(
                submission,
                state,
                themes,
                items,
                reply=(
                    "Por hoje, os temas pendentes ficaram cobertos. "
                    "O formulário completo continua abaixo, se quiser revisar."
                ),
                updated=[],
                rejected=[],
                focus_item_id=None,
                catalog=catalog,
            )

        pending = self._pending(theme, answered_ids)
        disagreement = bool(re.search(r"\bn[aã]o\b", _norm(message or ""))) and "confere" in _norm(message or "")
        if not pending:
            if speech.strip() and command is None:
                state["paused"] = False
            state["awaiting_confirm"] = True
            reply = self._summary(theme, submission.id, catalog, glossary)
            if disagreement:
                reply = (
                    "Ajuste a nota no formulário ao lado. "
                    "O trecho da sua fala continua na justificativa. "
                    "Quando fechar, diga confere.\n\n" + reply
                )
            return self._finish(
                submission,
                state,
                themes,
                items,
                reply=reply,
                updated=[],
                rejected=[],
                focus_item_id=None,
                catalog=catalog,
            )

        if state.get("paused") and speech.strip():
            state["paused"] = False
        if state.get("paused") and not speech.strip():
            return self._finish(
                submission,
                state,
                themes,
                items,
                reply=f"Paramos por hoje. Quando você voltar, seguimos de {theme['label']}.",
                updated=[],
                rejected=[],
                focus_item_id=None,
                catalog=catalog,
            )

        only_future = all(_is_future(item) for item in pending)
        if only_future and not speech.strip():
            reply = URGENCY_QUESTION
            if not previously_started:
                reply = f"{OPENING}\n\n{reply}"
            state["last_question"] = reply
            state["awaiting_confirm"] = False
            return self._finish(
                submission,
                state,
                themes,
                items,
                reply=reply,
                updated=[],
                rejected=[],
                focus_item_id=str(pending[0].id),
                catalog=catalog,
            )

        if not speech.strip() and state.get("last_question") and not choosing and command is None:
            return self._finish(
                submission,
                state,
                themes,
                items,
                reply=str(state["last_question"]),
                updated=[],
                rejected=[],
                focus_item_id=str(pending[0].id),
                catalog=catalog,
            )

        present_left = [item for item in pending if not _is_future(item)]
        phase = "hoje" if present_left else "urgencia"
        turn = self._converse(
            message=speech,
            history=history,
            theme_items=theme["items"],
            pending=pending,
            coverage={"answered": len(theme["items"]) - len(pending), "total": len(theme["items"])},
            theme_label=theme["label"],
            vocabulary=str(glossary.get("vocabulary_instruction") or "Responda em português do Brasil."),
            phase=phase,
        )
        reply = str(turn["reply"])
        if not previously_started and not speech.strip():
            reply = f"{OPENING}\n\n{reply}"

        updated, rejected, clarifications = self._persist_proposals(
            submission=submission,
            user_uuid=user_uuid,
            tenant_id=tenant_id,
            theme_items=theme["items"],
            proposals=turn["proposals"],
            speech=_theme_corpus(state, theme["key"]),
            history=history,
        )
        if clarifications:
            reply = reply.rstrip() + "\n\n" + " ".join(clarifications)

        answered_ids = self._answered_ids(submission.id)
        pending_after = self._pending(theme, answered_ids)
        present_after = [item for item in pending_after if not _is_future(item)]
        touched = {row["assessment_item_id"] for row in updated + rejected}
        attempted_future = any(
            _is_future(item) for item in theme["items"] if str(item.id) in touched
        )
        focus = turn.get("focus_item_id")
        if focus not in {str(item.id) for item in theme["items"]}:
            focus = str(pending_after[0].id) if pending_after else None
        if not pending_after:
            reply = self._summary(theme, submission.id, catalog, glossary)
            state["awaiting_confirm"] = True
            focus = None
        elif not present_after and not attempted_future:
            reply = URGENCY_QUESTION
            focus = str(pending_after[0].id)
            state["awaiting_confirm"] = False
        else:
            state["awaiting_confirm"] = False
        state["last_question"] = reply
        return self._finish(
            submission,
            state,
            themes,
            items,
            reply=reply,
            updated=updated,
            rejected=rejected,
            focus_item_id=focus,
            catalog=catalog,
        )

    def _ordered_themes(self, items: list[AssessmentItem], catalog, glossary=None) -> list[dict[str, Any]]:
        buckets: dict[str, dict[str, Any]] = {}
        for item in items:
            info = describe_item(item, catalog, glossary)
            key = f"{info['dimension_key']}|{info['domain_key']}"
            bucket = buckets.get(key)
            if bucket is None:
                bucket = {
                    "key": key,
                    "dimension_key": info["dimension_key"],
                    "domain_key": info["domain_key"],
                    "label": info["theme_label"],
                    "items": [],
                }
                buckets[key] = bucket
            bucket["items"].append(item)
        themes = list(buckets.values())
        for theme in themes:
            theme["items"].sort(
                key=lambda item: (
                    1 if _is_future(item) else 0,
                    item.legacy_id_ques if item.legacy_id_ques is not None else 10**9,
                    str(item.id),
                )
            )
        themes.sort(
            key=lambda theme: (
                catalog.dim_rank(theme["dimension_key"]),
                catalog.dom_rank(theme["domain_key"]),
                theme["key"],
            )
        )
        return themes

    def _find_theme(
        self,
        themes: list[dict[str, Any]],
        dimension_key: str | None,
        domain_key: str | None,
    ) -> dict[str, Any] | None:
        for theme in themes:
            if dimension_key and theme["dimension_key"] != dimension_key:
                continue
            if domain_key and theme["domain_key"] != domain_key:
                continue
            return theme
        return None

    def _find_theme_by_key(self, themes: list[dict[str, Any]], key: str | None) -> dict[str, Any] | None:
        if not key:
            return None
        for theme in themes:
            if theme["key"] == key:
                return theme
        return None

    def _answered_ids(self, submission_id) -> set:
        return {
            row.assessment_item_id
            for row in AssessmentResponse.query.filter_by(submission_id=submission_id).all()
        }

    def _pending(self, theme: dict[str, Any], answered_ids: set) -> list[AssessmentItem]:
        return [item for item in theme["items"] if item.id not in answered_ids]

    def _next_pending(
        self,
        themes: list[dict[str, Any]],
        state: dict[str, Any],
        answered_ids: set,
    ) -> dict[str, Any] | None:
        skipped = set(state.get("skipped") or [])
        confirmed = set(state.get("confirmed") or [])
        for theme in themes:
            if theme["key"] in skipped or theme["key"] in confirmed:
                continue
            if self._pending(theme, answered_ids):
                return theme
        for theme in themes:
            if theme["key"] in skipped and self._pending(theme, answered_ids):
                state["skipped"] = [key for key in state["skipped"] if key != theme["key"]]
                return theme
        return None

    def _summary(self, theme: dict[str, Any], submission_id, catalog, glossary) -> str:
        rows = {
            row.assessment_item_id: row
            for row in AssessmentResponse.query.filter_by(submission_id=submission_id).all()
        }
        lines = ["Anotei o que você contou neste tema."]
        for item in theme["items"]:
            row = rows.get(item.id)
            if row is None or row.selected_value is None:
                continue
            info = describe_item(item, catalog, glossary)
            grade = int(row.selected_value)
            label = _grade_label(item, grade) or "sem rótulo"
            excerpt = ""
            if isinstance(row.raw_response, dict):
                excerpt = str(row.raw_response.get("justification") or "").strip()
            quote = f' — "{excerpt}"' if excerpt else ""
            lines.append(f"{_compact_subject(info, item)}: **{label} ({grade})**{quote}")
        lines.append("Confere?")
        return "\n".join(lines)

    def _confirm_theme(self, submission, theme: dict[str, Any]) -> None:
        item_ids = [item.id for item in theme["items"]]
        rows = AssessmentResponse.query.filter(
            AssessmentResponse.submission_id == submission.id,
            AssessmentResponse.assessment_item_id.in_(item_ids),
        ).all()
        for row in rows:
            raw = dict(row.raw_response) if isinstance(row.raw_response, dict) else {}
            raw["origem"] = MARK_CONFIRMED
            row.raw_response = raw

    def _finish(
        self,
        submission,
        state: dict[str, Any],
        themes: list[dict[str, Any]],
        items: list[AssessmentItem],
        *,
        reply: str,
        updated: list[dict[str, Any]],
        rejected: list[dict[str, Any]],
        focus_item_id: str | None,
        catalog,
    ) -> dict[str, Any]:
        submission.conversation_script = {
            "started": bool(state.get("started")),
            "paused": bool(state.get("paused")),
            "awaiting_confirm": bool(state.get("awaiting_confirm")),
            "current": state.get("current"),
            "skipped": list(state.get("skipped") or []),
            "confirmed": list(state.get("confirmed") or []),
            "visited": list(state.get("visited") or []),
            "last_question": state.get("last_question"),
            "utterances": dict(state.get("utterances") or {}),
        }
        db.session.commit()
        theme = self._find_theme_by_key(themes, state.get("current"))
        answered_ids = self._answered_ids(submission.id)
        theme_index = 0
        if theme is not None:
            theme_index = next(
                (index + 1 for index, candidate in enumerate(themes) if candidate["key"] == theme["key"]),
                0,
            )
        return {
            "reply": reply,
            "updated_items": updated,
            "rejected": rejected,
            "focus_item_id": focus_item_id,
            "theme_done": bool(state.get("awaiting_confirm")),
            "awaiting_confirm": bool(state.get("awaiting_confirm")),
            "paused": bool(state.get("paused")),
            "coverage": {
                "theme_index": theme_index,
                "theme_count": len(themes),
                "answered": sum(1 for item in items if item.id in answered_ids),
                "total": len(items),
                "theme_label": theme["label"] if theme else "",
                "dimension_key": theme["dimension_key"] if theme else "",
                "domain_key": theme["domain_key"] if theme else "",
            },
            "theme_form": self._theme_form(
                theme, submission.id, focus_item_id, catalog, getattr(self, "_glossary", None)
            ) if theme else [],
            "submission_id": str(submission.id),
        }

    def _theme_form(self, theme: dict[str, Any], submission_id, focus_item_id: str | None, catalog, glossary=None) -> list[dict[str, Any]]:
        rows = {
            row.assessment_item_id: row
            for row in AssessmentResponse.query.filter_by(submission_id=submission_id).all()
        }
        form = []
        for item in theme["items"]:
            info = describe_item(item, catalog, glossary)
            row = rows.get(item.id)
            raw = row.raw_response if row is not None and isinstance(row.raw_response, dict) else {}
            origem = raw.get("origem")
            justification = raw.get("justification")
            selected = row.selected_value if row is not None else None
            grade = int(selected) if selected is not None else None
            if selected is None:
                state_name = "aguardando"
            elif origem == MARK_CONFIRMED:
                state_name = "confirmada"
            elif origem == MARK_INFERRED:
                state_name = "inferida"
            else:
                state_name = "manual"
            form.append(
                {
                    "id": str(item.id),
                    "question_text": apply_swaps(item.question_text, glossary),
                    "temporal_label": info["temporal_label"],
                    "state": state_name,
                    "selected_value": selected,
                    "option_index": raw.get("option_index"),
                    "grade_label": _grade_label(item, grade),
                    "justification": justification,
                    "origem": origem,
                    "focused": str(item.id) == focus_item_id,
                    "options": [
                        {"grade": entry.get("grade"), "label": entry.get("label") or ""}
                        for entry in _grades_of(item)
                    ],
                }
            )
        return form

    def _converse(
        self,
        *,
        message: str,
        history: list[dict[str, Any]],
        theme_items: list[AssessmentItem],
        pending: list[AssessmentItem],
        coverage: dict[str, Any],
        theme_label: str = "",
        vocabulary: str = "Responda em português do Brasil.",
        phase: str = "hoje",
    ) -> dict[str, Any]:
        if not theme_items:
            return {"reply": "Este tema não tem perguntas no catálogo.", "proposals": [], "focus_item_id": None, "theme_done": False}

        system = self._system_prompt(theme_items, pending, coverage, theme_label, vocabulary, phase)
        messages = []
        for turn in history[-12:]:
            role = "assistant" if turn.get("role") == "assistant" else "user"
            content = str(turn.get("content") or "").strip()
            if content:
                messages.append({"role": role, "content": content})
        if message.strip():
            messages.append({"role": "user", "content": message.strip()})
        if not messages or messages[-1]["role"] != "user":
            messages.append(
                {
                    "role": "user",
                    "content": "Faça uma pergunta aberta sobre este tema. Uma pergunta só.",
                }
            )

        try:
            raw = run_agent(
                "estrategico",
                "conversa_avaliacao",
                prompt="",
                max_tokens=1800,
                system=system,
                temperature=0.4,
                messages=messages,
            )
            payload = _extract_payload(raw)
        except Exception as exc:
            logger.warning("Conversa do diagnóstico sem modelo: %s", exc)
            mark_fallback()
            return {
                "reply": self._fallback_reply(pending, coverage),
                "proposals": [],
                "focus_item_id": str(pending[0].id) if pending else None,
                "theme_done": False,
            }

        reply = str(payload.get("reply") or "").strip() or self._fallback_reply(pending, coverage)
        proposals = payload.get("proposals") or []
        if not isinstance(proposals, list):
            proposals = []
        focus = payload.get("focus_item_id")
        return {
            "reply": reply,
            "proposals": proposals,
            "focus_item_id": str(focus) if focus else None,
            "theme_done": bool(payload.get("theme_done")),
        }

    def _system_prompt(
        self,
        theme_items: list[AssessmentItem],
        pending: list[AssessmentItem],
        coverage: dict[str, Any],
        theme_label: str,
        vocabulary: str,
        phase: str,
    ) -> str:
        catalog = catalog_for(getattr(theme_items[0], "framework_id", None) if theme_items else None)
        pending_payload = []
        for item in pending:
            info = describe_item(item, catalog)
            pending_payload.append(
                {
                    "assessment_item_id": str(item.id),
                    "pergunta": item.question_text,
                    "tempo": info["temporal_label"],
                    "rubrica": _grades_of(item),
                }
            )
        phase_rule = (
            "Pergunte como isso é hoje. Ainda não pergunte urgência, prazo nem verba."
            if phase == "hoje"
            else (
                "As perguntas que faltam são de urgência. "
                f"Se ainda não perguntou, a reply deve ser exatamente: {URGENCY_QUESTION}"
            )
        )
        label = theme_label or "este tema"
        return (
            "Você é a DeXter e conduz uma entrevista com o gestor. "
            f"{vocabulary} "
            "Uma pergunta por vez, em português do Brasil, com as palavras do dia a dia do setor. "
            "Não leia a rubrica em voz alta. Não use sigla nem código (DA, FS, SV, HC, LA, Capacidades). "
            "Não repita a saudação inicial. "
            f"Tema, só para você: {label}. "
            f"Cobertura deste tema: {coverage['answered']} de {coverage['total']}. "
            f"{phase_rule} "
            "Cubra as perguntas pendentes com uma ou duas perguntas abertas ao longo do tema, "
            "mas faça só uma neste turno. "
            "Depois, uma pergunta curta só para o que ficou ambíguo. "
            "Devolva um único JSON com reply, proposals, focus_item_id e theme_done. "
            "proposals é uma lista de {assessment_item_id, selected_value, justification}. "
            "selected_value é o grau inteiro da rubrica, de 0 a 5. "
            "justification é um trecho literal de uma mensagem do gestor neste tema, copiado sem reescrever. "
            "Pode ser a mensagem atual ou uma anterior do mesmo tema. "
            "Não use uma fala de outro tema. "
            "Exemplo: se o gestor disse 'a matrícula continua presencial', "
            "justification é exatamente esse trecho, não um resumo. "
            "Sem esse trecho, não inclua a proposta. "
            "Não invente nota para o que ainda está ambíguo. "
            "focus_item_id é a pergunta que este turno está cobrindo. "
            "theme_done é true só quando cada pergunta pendente deste tema está em proposals. "
            "Não inclua texto fora do JSON.\n\n"
            f"Perguntas deste tema ainda sem resposta:\n"
            f"{json.dumps(pending_payload, ensure_ascii=False)}"
        )

    def _fallback_reply(self, pending: list[AssessmentItem], coverage: dict[str, Any]) -> str:
        if not pending:
            return (
                f"Este tema está coberto ({coverage['answered']} de {coverage['total']}). "
                "Confere?"
            )
        if all(_is_future(item) for item in pending):
            return URGENCY_QUESTION
        return f"Me conta, com as suas palavras: {_soften(pending[0].question_text)}"

    def _persist_proposals(
        self,
        *,
        submission,
        user_uuid: uuid.UUID,
        tenant_id: uuid.UUID,
        theme_items: list[AssessmentItem],
        proposals: list[dict[str, Any]],
        speech: str = "",
        history: list[dict[str, Any]] | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
        by_id = {str(item.id): item for item in theme_items}
        updated: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        clarifications: list[str] = []
        to_save: list[dict[str, Any]] = []
        seen: set[str] = set()

        for proposal in proposals:
            item_id = str(proposal.get("assessment_item_id") or "")
            item = by_id.get(item_id)
            if item is None or item_id in seen:
                continue
            try:
                grade = int(proposal.get("selected_value"))
            except (TypeError, ValueError):
                continue
            grades = _grades_of(item)
            valid = {int(entry["grade"]) for entry in grades if entry.get("grade") is not None}
            if valid and grade not in valid:
                continue
            justification = str(proposal.get("justification") or "").strip()
            if not speech_excerpt_ok(justification, speech):
                rejected.append({"assessment_item_id": item_id, "reason": "sem trecho da fala"})
                if not any("trecho" in line for line in clarifications):
                    clarifications.append(
                        "Não anotei essa nota: falta um trecho da sua fala que a sustente."
                    )
                continue
            meta = item.item_metadata or {}
            issue = futuro_coherence_issue(
                grade=grade,
                justification=justification,
                prefu=meta.get("prefu_ques"),
                rubric_grades=grades,
                question_label="A nota de urgência",
            )
            if issue:
                rejected.append({"assessment_item_id": item_id, "reason": issue})
                if not any("urgência" in line for line in clarifications):
                    clarifications.append(
                        "Não registrei essa nota de urgência: a justificativa não combina com o grau. "
                        "Há verba e prazo previstos, ou a adoção ainda está sem recurso?"
                    )
                continue
            seen.add(item_id)
            option_index = _option_index_for_grade(item, grade)
            to_save.append(
                {
                    "assessment_item_id": item_id,
                    "selected_value": grade,
                    "option_index": option_index,
                    "justification": justification,
                    "origem": MARK_INFERRED,
                }
            )
            updated.append(
                {
                    "assessment_item_id": item_id,
                    "selected_value": grade,
                    "option_index": option_index,
                    "justification": justification,
                    "origem": MARK_INFERRED,
                    "grade_label": _grade_label(item, grade),
                }
            )

        if to_save:
            self.assessment._upsert_responses(submission, user_uuid, tenant_id, to_save)
        return updated, rejected, clarifications
