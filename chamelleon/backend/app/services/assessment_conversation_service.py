"""Conversa por tema do diagnóstico. A nota de cada pergunta continua individual."""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from flask import g

from app.agents import mark_fallback, run_agent
from app.database.models import AssessmentItem, AssessmentResponse, db
from app.services.assessment_service import AssessmentService

logger = logging.getLogger(__name__)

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


def _theme_of(item: AssessmentItem) -> tuple[str, str]:
    meta = item.item_metadata or {}
    return (str(meta.get("dimension_key") or ""), str(meta.get("domain_key") or ""))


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


def _option_index_for_grade(item: AssessmentItem, grade: int) -> int | None:
    grades = _grades_of(item)
    for index, entry in enumerate(grades):
        if int(entry.get("grade", -1)) == grade:
            return index
    options = item.options or []
    if 0 <= grade < len(options):
        return grade
    return None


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
        items = (
            AssessmentItem.query.filter_by(framework_id=framework_id)
            .order_by(AssessmentItem.axis.asc(), AssessmentItem.legacy_id_ques.asc())
            .all()
        )
        theme_items = self._select_theme(items, dimension_key, domain_key, submission.id)
        if not theme_items and items:
            theme_items = items
        dim_key, dom_key = _theme_of(theme_items[0]) if theme_items else ("", "")
        theme_coverage = self._theme_coverage(submission.id, theme_items)
        pending = theme_coverage["pending_items"]

        reply, proposals = self._converse(
            message=message or "",
            history=history or [],
            theme_items=theme_items,
            pending=pending,
            coverage=theme_coverage,
        )

        updated, rejected, clarifications = self._persist_proposals(
            submission=submission,
            user_uuid=user_uuid,
            tenant_id=tenant_id,
            theme_items=theme_items,
            proposals=proposals,
        )
        if clarifications:
            reply = reply.rstrip() + "\n\n" + " ".join(clarifications)
        db.session.commit()

        fresh = self._theme_coverage(submission.id, theme_items)
        return {
            "reply": reply,
            "updated_items": updated,
            "rejected": rejected,
            "coverage": {
                "dimension_key": dim_key,
                "domain_key": dom_key,
                "answered": fresh["answered"],
                "total": fresh["total"],
                "pending": fresh["total"] - fresh["answered"],
            },
            "submission_id": str(submission.id),
        }

    def _select_theme(
        self,
        items: list[AssessmentItem],
        dimension_key: str | None,
        domain_key: str | None,
        submission_id,
    ) -> list[AssessmentItem]:
        if dimension_key or domain_key:
            chosen = []
            for item in items:
                dim, dom = _theme_of(item)
                if dimension_key and dim != dimension_key:
                    continue
                if domain_key and dom != domain_key:
                    continue
                chosen.append(item)
            return chosen

        answered = {
            row.assessment_item_id
            for row in AssessmentResponse.query.filter_by(submission_id=submission_id).all()
        }
        pending_by_theme: dict[tuple[str, str], list[AssessmentItem]] = {}
        for item in items:
            if item.id in answered:
                continue
            pending_by_theme.setdefault(_theme_of(item), []).append(item)
        if not pending_by_theme:
            return items[:1]
        return max(pending_by_theme.values(), key=len)

    def _theme_coverage(self, submission_id, theme_items: list[AssessmentItem]) -> dict[str, Any]:
        answered = {
            row.assessment_item_id
            for row in AssessmentResponse.query.filter_by(submission_id=submission_id).all()
        }
        pending = [item for item in theme_items if item.id not in answered]
        return {
            "answered": len(theme_items) - len(pending),
            "total": len(theme_items),
            "pending_items": pending,
        }

    def _converse(
        self,
        *,
        message: str,
        history: list[dict[str, Any]],
        theme_items: list[AssessmentItem],
        pending: list[AssessmentItem],
        coverage: dict[str, Any],
    ) -> tuple[str, list[dict[str, Any]]]:
        if not theme_items:
            return "Este tema não tem perguntas no catálogo.", []

        system = self._system_prompt(theme_items, pending, coverage)
        messages = []
        for turn in history[-12:]:
            role = "assistant" if turn.get("role") == "assistant" else "user"
            content = str(turn.get("content") or "").strip()
            if content:
                messages.append({"role": role, "content": content})
        if message.strip():
            messages.append({"role": "user", "content": message.strip()})
        elif not messages:
            messages.append(
                {
                    "role": "user",
                    "content": "Vamos começar este tema. Faça uma pergunta de ancoragem.",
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
            return self._fallback_reply(pending, coverage), []

        reply = str(payload.get("reply") or "").strip() or self._fallback_reply(pending, coverage)
        proposals = payload.get("proposals") or []
        if not isinstance(proposals, list):
            proposals = []
        return reply, proposals

    def _system_prompt(
        self,
        theme_items: list[AssessmentItem],
        pending: list[AssessmentItem],
        coverage: dict[str, Any],
    ) -> str:
        dim, dom = _theme_of(theme_items[0])
        pending_payload = []
        for item in pending:
            pending_payload.append(
                {
                    "assessment_item_id": str(item.id),
                    "pergunta": item.question_text,
                    "tempo": (item.item_metadata or {}).get("prefu_ques"),
                    "rubrica": _grades_of(item),
                }
            )
        return (
            "Você é o consultor do diagnóstico de maturidade. Converse por tema, "
            "em português, como uma pessoa — não leia o formulário em voz alta. "
            f"Tema atual: dimensão {dim or 'geral'}, domínio {dom or 'geral'}. "
            f"Cobertura deste tema: {coverage['answered']} de {coverage['total']} respondidas. "
            "Pergunte só o que ainda falta. Ao final de cada turno devolva um único JSON "
            "com a chave reply (texto para o gestor) e proposals "
            "(lista de {assessment_item_id, selected_value, justification}). "
            "selected_value é o grau inteiro da rubrica, de 0 a 5. "
            "Inclua em proposals somente o que a conversa já deixou claro. "
            "Não invente nota para pergunta ainda ambígua. "
            "Não inclua texto fora do JSON.\n\n"
            f"Perguntas deste tema ainda sem resposta:\n"
            f"{json.dumps(pending_payload, ensure_ascii=False)}"
        )

    def _fallback_reply(self, pending: list[AssessmentItem], coverage: dict[str, Any]) -> str:
        if not pending:
            return (
                f"Este tema está coberto ({coverage['answered']} de {coverage['total']}). "
                "O que ainda não entrou na conversa continua no formulário."
            )
        nxt = pending[0]
        tempo = "futuro" if str((nxt.item_metadata or {}).get("prefu_ques")).upper() == "F" else "presente"
        return (
            f"Neste tema, {coverage['answered']} de {coverage['total']} já têm nota. "
            f"Me conta, no {tempo}, como está isto: {nxt.question_text}"
        )

    def _persist_proposals(
        self,
        *,
        submission,
        user_uuid: uuid.UUID,
        tenant_id: uuid.UUID,
        theme_items: list[AssessmentItem],
        proposals: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
        by_id = {str(item.id): item for item in theme_items}
        updated: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        clarifications: list[str] = []
        to_save: list[dict[str, Any]] = []

        for proposal in proposals:
            item_id = str(proposal.get("assessment_item_id") or "")
            item = by_id.get(item_id)
            if item is None:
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
            meta = item.item_metadata or {}
            issue = futuro_coherence_issue(
                grade=grade,
                justification=justification,
                prefu=meta.get("prefu_ques"),
                rubric_grades=grades,
                question_label="A nota de Futuro",
            )
            if issue:
                rejected.append({"assessment_item_id": item_id, "reason": issue})
                clarifications.append(
                    "Não registrei essa nota de Futuro: a justificativa não combina com o grau. "
                    "Há verba e prazo previstos, ou a adoção ainda está sem recurso?"
                )
                continue
            option_index = _option_index_for_grade(item, grade)
            to_save.append(
                {
                    "assessment_item_id": item_id,
                    "selected_value": grade,
                    "option_index": option_index,
                    "justification": justification or None,
                }
            )
            updated.append(
                {
                    "assessment_item_id": item_id,
                    "selected_value": grade,
                    "option_index": option_index,
                    "justification": justification or None,
                }
            )

        if to_save:
            self.assessment._upsert_responses(submission, user_uuid, tenant_id, to_save)
        return updated, rejected, clarifications
