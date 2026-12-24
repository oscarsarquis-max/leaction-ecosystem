"""Proposta da DeXter pelo valor: instrução, conferência e uma nova tentativa."""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from app.services.manager_language import apply_swaps, manager_sentence
from app.services.sector_glossary import contains_forbidden, fold

_MONTHS = (
    "janeiro",
    "fevereiro",
    "marco",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
_HELPERS = {"fazer", "ajudar", "conseguir", "permitir", "garantir", "poderiamos", "podemos"}
_VERB = re.compile(
    r"\b\w+(?:ar|er|ir|arem|erem|irem|ando|endo|indo|am|em)\b"
    r"|\b\w{5,}(?:e)\b"
)
_SOLUTION = (
    "usando",
    "atraves de",
    "por meio de",
    "implementar",
    "implantar",
    "adotar o",
    "adotar a",
    "criar um",
    "criar uma",
    "com o portal",
    "com o painel",
    "com o aplicativo",
    "com o sistema",
    "com a plataforma",
    "com a ferramenta",
)
_MATURITY = (
    "maturidade",
    "nota do diagnostico",
    "nota de maturidade",
    "rodada de diagnostico",
    "nota da dimensao",
)
_ENGLISH = re.compile(
    r"\b(toolkit|sprint|framework|dashboard|onboarding|design thinking|problem validation)\b",
    re.IGNORECASE,
)
_GENERIC_TITLE = (
    "a equipe avanca em",
    "o resultado aparece no dia a dia",
    "criar valor para quem a organizacao atende",
)


def technology_terms(glossary: dict[str, Any] | None) -> list[str]:
    terms = [str(item) for item in ((glossary or {}).get("forbidden_title_terms") or [])]
    for extra in ("portal", "painel", "aplicativo", "sistema", "plataforma", "ferramenta", "toolkit"):
        if extra not in terms:
            terms.append(extra)
    return terms


def _has_content_verb(text: str) -> bool:
    for match in _VERB.finditer(fold(text)):
        if match.group(0) not in _HELPERS:
            return True
    return False


def _composed_question(question: str) -> bool:
    folded = fold(question)
    if folded.count("como poderiamos") > 1 or ";" in question:
        return True
    for match in re.finditer(r"\se\s", folded):
        left = folded[: match.start()]
        right = folded[match.end() :]
        if _has_content_verb(left) and _has_content_verb(right):
            return True
    if " e tambem " in folded:
        return True
    return False


def _viewpoint_tokens(glossary: dict[str, Any] | None) -> list[str]:
    tokens = [fold(item) for item in ((glossary or {}).get("stakeholders") or []) if str(item).strip()]
    label = fold(str((glossary or {}).get("organization_label") or "")).strip()
    if label:
        tokens.append(label)
    tokens.extend(["escola", "empresa", "organizacao", "equipe", "turma", "familias", "familia"])
    return [token for token in tokens if token]


def _has_viewpoint(text: str, glossary: dict[str, Any] | None) -> bool:
    folded = fold(text)
    return any(token in folded for token in _viewpoint_tokens(glossary))


def _has_deadline(metric: str) -> bool:
    folded = fold(metric)
    if any(month in folded for month in _MONTHS):
        return True
    if re.search(r"\b20\d{2}\b", folded):
        return True
    return bool(
        re.search(
            r"\b(ate|em ate|dentro de|prazo|dias?|semanas?|mes|meses|trimestre|semestre|bimestre)\b",
            folded,
        )
    )


def check_value_proposal(
    proposal: dict[str, Any] | None,
    glossary: dict[str, Any] | None = None,
    *,
    block_name: str = "",
) -> list[str]:
    row = proposal or {}
    title = str(row.get("title") or "").strip()
    question = str(row.get("question") or "").strip()
    metric = str(row.get("metric") or "").strip()
    reasons: list[str] = []
    terms = technology_terms(glossary)

    if not title:
        reasons.append("O título está vazio.")
    else:
        if contains_forbidden(title, terms):
            reasons.append("O título usa nome de tecnologia.")
        if any(mold in fold(title) for mold in _GENERIC_TITLE):
            reasons.append("O título ainda é o modelo genérico.")
        if block_name and fold(title) == fold(block_name):
            reasons.append("O título repete o nome do bloco, sem dizer o valor.")
        if not _has_viewpoint(title, glossary):
            reasons.append("O título precisa dizer o valor para alguém.")
        if title[:1].islower():
            reasons.append("O título começa em minúscula.")

    if not question:
        reasons.append("A pergunta está vazia.")
    else:
        if not fold(question).startswith("como poderiamos"):
            reasons.append('A pergunta precisa começar com "Como poderíamos".')
        if not _has_viewpoint(question, glossary):
            reasons.append("A pergunta precisa do ponto de vista de quem é atendido ou da organização.")
        if _composed_question(question):
            reasons.append("A pergunta junta dois objetivos.")
        folded_question = fold(question)
        if any(marker in folded_question for marker in _SOLUTION) or contains_forbidden(question, terms):
            reasons.append("A pergunta já diz a solução.")
        if block_name and fold(block_name) in folded_question and "criar valor" in folded_question:
            reasons.append("A pergunta já diz a solução.")

    if not metric:
        reasons.append("A métrica está vazia.")
    else:
        folded_metric = fold(metric)
        if any(marker in folded_metric for marker in _MATURITY):
            reasons.append("A métrica não pode ser a nota de maturidade do diagnóstico.")
        if not re.search(r"\d", metric):
            reasons.append("A métrica precisa de um número.")
        if not _has_deadline(metric):
            reasons.append("A métrica precisa de um prazo.")

    blob = " ".join([title, question, metric])
    if _ENGLISH.search(blob):
        reasons.append("A proposta precisa estar em português do gestor.")
    return reasons


def clean_proposal(proposal: dict[str, Any], glossary: dict[str, Any] | None) -> dict[str, str]:
    question = manager_sentence(apply_swaps(proposal.get("question"), glossary), glossary)
    if question and fold(question).startswith("como poderiamos") and not question.endswith("?"):
        question = question.rstrip(".") + "?"
    return {
        "title": manager_sentence(apply_swaps(proposal.get("title"), glossary), glossary),
        "question": question,
        "metric": manager_sentence(apply_swaps(proposal.get("metric"), glossary), glossary),
    }


def parse_proposal(raw: str) -> dict[str, str]:
    text = str(raw or "").strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("A DeXter não devolveu a proposta em JSON.")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("A DeXter não devolveu a proposta em JSON.")
    return {
        "title": str(data.get("title") or data.get("titulo") or "").strip(),
        "question": str(data.get("question") or data.get("como_poderiamos") or data.get("pergunta") or "").strip(),
        "metric": str(data.get("metric") or data.get("metrica_de_sucesso") or data.get("metrica") or "").strip(),
    }


def proposal_prompt(context: dict[str, Any], *, retry_reasons: list[str] | None = None) -> str:
    glossary = context.get("glossary") or {}
    stakeholders = ", ".join(str(item) for item in (glossary.get("stakeholders") or []) if str(item).strip())
    terms = ", ".join(technology_terms(glossary))
    retry = ""
    if retry_reasons:
        retry = "A tentativa anterior falhou nestas regras: " + " ".join(retry_reasons) + " Corrija e devolva outro JSON.\n"
    quotes = context.get("falas") or []
    quote_text = "\n".join(f"- {item}" for item in quotes) if quotes else "- Nenhuma fala registrada neste tema."
    return f"""Você é a DeXter. Escreva a proposta de uma iniciativa pelo valor, em português do Brasil, na língua de quem gere a organização.

{retry}SETOR: {context.get("sector") or "não informado"}
ORGANIZAÇÃO: {glossary.get("organization_label") or "organização"}
QUEM É ATENDIDO: {stakeholders or "quem a organização atende"}
{glossary.get("vocabulary_instruction") or "Responda em português do Brasil."}

TEMA: {context.get("theme") or "não informado"}
URGÊNCIA: {context.get("urgency") or "não informada"}
PRÁTICA DE HOJE: {context.get("practice") or "não informada"}
TÍTULO ATUAL: {context.get("title") or ""}
POR QUE EXISTE: {context.get("why") or ""}
ENTREGA DO BLOCO: {context.get("deliverable") or "não informada"}
COMO SE FAZ: {context.get("method") or "não informado"}
FALAS DA ENTREVISTA DESTE TEMA:
{quote_text}

REGRAS:
- O título diz o valor para alguém ({stakeholders or "quem é atendido"} ou a {glossary.get("organization_label") or "organização"}). Sem nome de tecnologia: {terms}.
- A pergunta começa com "Como poderíamos", do ponto de vista de quem é atendido ou da organização, com uma ideia só. Não use "e" para juntar dois objetivos. Não diga a solução.
- A métrica é um resultado observável com número e prazo. Exemplo: "70% das turmas com a recuperação começando em até 7 dias, até março". Nunca use a nota de maturidade do diagnóstico.
- Não invente fala da organização. Use as falas acima só se existirem.
- Resposta: um único JSON com title, question e metric. Sem markdown.
"""


def write_value_proposal(
    context: dict[str, Any],
    invoke: Callable[..., str],
) -> dict[str, Any]:
    glossary = context.get("glossary") or {}
    block_name = str(context.get("block") or "")
    reasons: list[str] = []
    last: dict[str, str] = {}
    for attempt in range(2):
        try:
            raw = invoke(
                proposal_prompt(context, retry_reasons=reasons or None),
                max_tokens=500,
                temperature=0.3,
            )
            last = clean_proposal(parse_proposal(raw), glossary)
            reasons = check_value_proposal(last, glossary, block_name=block_name)
            if not reasons:
                return {"ok": True, "proposal": last, "reasons": []}
        except Exception as exc:
            reasons = [str(exc) or "A DeXter não conseguiu escrever a proposta."]
            last = {}
        if attempt == 0:
            continue
    return {"ok": False, "proposal": None, "reasons": reasons, "last": last}
