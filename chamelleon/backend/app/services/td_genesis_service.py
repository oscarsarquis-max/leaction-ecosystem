"""Motor de Gênese TD — Decision Engine legado sobre Bedrock Claude."""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from flask import g

from app.core.journey_constants import (
    JOURNEY_CONCLUIDO,
    JOURNEY_ERRO_IA,
    JOURNEY_PENDENTE,
    JOURNEY_PROCESSANDO,
)
from app.core.sector_constants import DOMAIN_NAMES_PT, LEGACY_DOMAIN_ID_TO_KEY
from app.core.td_constants import (
    ASSESSMENT_DOMAIN_TO_TD,
    TD_AI_MAX_TOKENS,
    TD_BOARD_SLOT_COUNT,
    TD_GENESE_MAX_SPRINTS,
    TD_GENESE_ONDA1_ATIVAS,
    TD_GENESIS_OUTPUT_SCHEMA,
    TD_GENESIS_SYSTEM_CONTRACT,
    TD_OFFICIAL_DOMAINS,
    TD_OFFICIAL_DOMAINS_SET,
    read_area_tematica,
)
from app.database.models import AssessmentSubmission, Tenant, db
from app.agents import mark_fallback, record_outcome, run_agent
from app.models.okr_models import OkrCheckin, OkrKeyResult, OkrObjective
from app.models.td_models import TdKanbanStage, TdOriginType, TdPlan, TdSprint
from app.services.client_journey_service import (
    build_journey_payload,
    set_journey_status,
)
from app.services.diagnostic_scoring_service import maturity_scores_snapshot
from app.database.models import FrameworkBlock
from app.services.manager_language import manager_sentence
from app.services.sector_glossary import glossary_for_tenant
from app.services.td_framework_gap_service import (
    build_block_candidates,
    annotate_priority,
    build_urgency_catalog,
    format_block_catalog_for_prompt,
    future_scale_is_urgency,
    parse_block_id,
    pick_recommended,
    urgency_threshold_for,
)
from app.services.td_genesis_language import (
    accept_school_title,
    format_preferred_swaps,
    polish_justifications,
    scrub_manager_text,
)
from app.services.td_gemba_facts import (
    EMPTY_GEMBA_NOTE,
    collect_gemba_facts,
)

logger = logging.getLogger(__name__)

_GENESIS_PHASE_KEY = "_genesis_phase"
_GENESIS_FINDINGS_KEY = "_genesis_findings"


def _plain_sprint_title(ai_title: Any, block_name: str) -> str:
    title = re.sub(
        r"\[(?:TÁTICO|TATICO|DIM[^\]]*)\]\s*",
        "",
        str(ai_title or ""),
        flags=re.IGNORECASE,
    ).strip()
    if not title:
        title = str(block_name or "Desafio do diagnóstico").strip()
    return title[:255]


def _set_genesis_phase(tenant: Tenant, phase: str) -> None:
    ctx = dict(tenant.context_data or {})
    ctx[_GENESIS_PHASE_KEY] = phase
    tenant.context_data = ctx


def _remember_genesis_findings(tenant: Tenant, snapshot: dict) -> None:
    from app.services.genesis_findings import build_genesis_findings

    ctx = dict(tenant.context_data or {})
    ctx[_GENESIS_FINDINGS_KEY] = build_genesis_findings(snapshot)
    tenant.context_data = ctx


def _clear_genesis_phase(tenant: Tenant) -> None:
    ctx = dict(tenant.context_data or {})
    changed = False
    for key in (_GENESIS_PHASE_KEY, _GENESIS_FINDINGS_KEY):
        if key in ctx:
            del ctx[key]
            changed = True
    if changed:
        tenant.context_data = ctx


def _extract_json_object(raw: str) -> dict[str, Any]:
    if raw is None:
        raise ValueError("Resposta vazia do modelo.")
    limpo = raw.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", limpo, re.DOTALL | re.IGNORECASE)
    if fence:
        limpo = fence.group(1).strip()
    try:
        data = json.loads(limpo)
    except json.JSONDecodeError:
        start = limpo.find("{")
        end = limpo.rfind("}")
        data = None
        if start >= 0 and end > start:
            try:
                data = json.loads(limpo[start : end + 1])
            except json.JSONDecodeError:
                data = None
        if data is None:
            data = _recover_truncated_sprints(limpo)
        if data is None:
            raise ValueError("IA não retornou JSON válido.")
    if not isinstance(data, dict):
        raise ValueError("JSON da IA deve ser um objeto.")
    return data


def _recover_truncated_sprints(text: str) -> dict[str, Any] | None:
    """Aproveita os objetos de sprint já fechados quando o modelo estoura o limite."""
    array_at = text.find("[")
    if array_at < 0:
        return None
    sprints: list[dict[str, Any]] = []
    cursor = array_at + 1
    while cursor < len(text):
        brace = text.find("{", cursor)
        if brace < 0:
            break
        end = _end_of_json_object(text, brace)
        if end is None:
            break
        try:
            item = json.loads(text[brace:end])
        except json.JSONDecodeError:
            break
        if isinstance(item, dict):
            sprints.append(item)
        cursor = end
    if not sprints:
        return None
    logger.warning(
        "JSON da Gênese veio cortado; %s sprints completas foram aproveitadas.",
        len(sprints),
    )
    return {"sprints": sprints}


def _end_of_json_object(text: str, start: int) -> int | None:
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index + 1
    return None


def _coerce_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def resolve_td_domain(raw: Any) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text in TD_OFFICIAL_DOMAINS_SET:
        return text
    lower = text.lower()
    if lower in ASSESSMENT_DOMAIN_TO_TD:
        return ASSESSMENT_DOMAIN_TO_TD[lower]
    # chave canônica curta (ds, bm, …)
    if lower in ASSESSMENT_DOMAIN_TO_TD:
        return ASSESSMENT_DOMAIN_TO_TD[lower]
    for official in TD_OFFICIAL_DOMAINS:
        if official.lower() in lower or lower in official.lower():
            return official
    return None


class TdGenesisService:
    """Gera Plano + Sprints TD sob comando do usuário e avança a jornada."""

    def generate_plan(self, *, force: bool = True) -> dict[str, Any]:
        tenant_id = self._tenant_id()
        tenant = db.session.get(Tenant, tenant_id)
        if not tenant:
            raise ValueError("Tenant não encontrado.")

        if not self._latest_completed_submission(tenant_id):
            raise ValueError(
                "É necessário concluir a avaliação antes de gerar o plano de TD."
            )

        from app.services.client_journey_service import _context_is_complete

        if not _context_is_complete(tenant.context_data or {}):
            raise ValueError(
                "Preencha o contexto organizacional (Meus Dados) antes de gerar o plano de TD."
            )

        if not force:
            existing = TdPlan.query.filter_by(tenant_id=tenant_id, is_active=True).first()
            if existing:
                return {
                    "plan": existing.to_dict(include_sprints=True),
                    "journey": build_journey_payload(tenant),
                    "generated_count": 0,
                    "reused": True,
                    "message": "O roadmap ativo foi mantido.",
                }

        set_journey_status(tenant, JOURNEY_PENDENTE)
        _set_genesis_phase(tenant, "A DeXter está lendo o seu diagnóstico…")
        db.session.commit()

        try:
            set_journey_status(tenant, JOURNEY_PROCESSANDO)
            survey_snapshot = self._build_survey_snapshot(tenant_id)
            submission = self._latest_completed_submission(tenant_id)
            framework_id = getattr(submission, "framework_id", None) if submission else None
            urgency_scale = future_scale_is_urgency(framework_id)
            glossary = glossary_for_tenant(tenant_id)
            watch: list[dict[str, Any]] = []
            if submission is not None and framework_id and urgency_scale:
                catalog = build_urgency_catalog(submission)
                block_candidates = catalog["candidates"]
                sustain = catalog["pontos_a_sustentar"]
                watch = catalog["sem_urgencia_agora"]
                survey_snapshot["pares"] = catalog["pares"]
                survey_snapshot["limiar_urgencia"] = catalog["limiar"]
                if catalog["mensagem"]:
                    survey_snapshot["sem_sprint_de_framework"] = catalog["mensagem"]
            else:
                block_candidates = build_block_candidates(submission) if submission else []
                sustain = []
            survey_snapshot["escala_futuro"] = "urgencia" if urgency_scale else "ambicao"
            survey_snapshot["termos_proibidos"] = list(glossary.get("forbidden_title_terms") or [])
            survey_snapshot["instrucao_vocabulario"] = glossary.get("vocabulary_instruction")
            survey_snapshot["trocas_preferidas"] = list(glossary.get("preferred_swaps") or [])
            survey_snapshot["trocas_seguras"] = list(glossary.get("safe_swaps") or [])
            survey_snapshot["termos_do_gestor"] = list(glossary.get("manager_text_terms") or [])
            survey_snapshot["block_candidates"] = block_candidates
            survey_snapshot["block_pairs_with_gap"] = len(block_candidates)
            survey_snapshot["pontos_a_sustentar"] = sustain
            survey_snapshot["sem_urgencia_agora"] = watch
            facts = self._gemba_facts(tenant_id)
            survey_snapshot["gemba"] = {
                "periodo_dias": facts.get("period_days"),
                "perfil": facts.get("profile"),
                "total": facts.get("total") or 0,
                "resumo": facts.get("summary") or EMPTY_GEMBA_NOTE,
                "causa_principal": facts.get("primary_cause"),
                "unidade": facts.get("unit_label"),
            }
            if not facts.get("has_occurrences"):
                survey_snapshot["gemba_nota"] = EMPTY_GEMBA_NOTE
            elif not facts.get("recurrent"):
                survey_snapshot["gemba_nota"] = (
                    "Há ocorrências do gemba no período, abaixo do limiar para virar desafio."
                )
            _remember_genesis_findings(tenant, survey_snapshot)
            _set_genesis_phase(
                tenant,
                "A DeXter está cruzando urgência e prática atual…"
                if urgency_scale
                else "A DeXter está cruzando o diagnóstico com a prática atual…",
            )
            db.session.commit()
            prompt = self._build_prompt(
                tenant,
                survey_snapshot,
                facts,
                block_candidates,
                urgency_scale=urgency_scale,
                sustain=sustain,
                watch=watch,
            )
            _set_genesis_phase(tenant, "A DeXter está montando o roadmap…")
            db.session.commit()
            raw = run_agent(
                "estrategico",
                "genese",
                prompt=prompt,
                max_tokens=TD_AI_MAX_TOKENS,
            )
            ai_payload = _extract_json_object(raw)
            sprints_raw = self._normalize_sprints(
                ai_payload, survey_snapshot, facts, block_candidates
            )
            objectives_note = self._link_key_results(tenant_id, sprints_raw)
            survey_snapshot["objetivos"] = objectives_note or "vinculados"
            _set_genesis_phase(tenant, "Organizando os desafios…")
            db.session.commit()
            plan = self._materialize_plan(
                tenant_id=tenant_id,
                survey_snapshot=survey_snapshot,
                sprints_raw=sprints_raw,
                ai_payload=ai_payload,
            )

            set_journey_status(tenant, JOURNEY_CONCLUIDO)
            _clear_genesis_phase(tenant)
            tenant.has_active_project = True
            db.session.commit()
            record_outcome(None, str(plan.id))

            return {
                "plan": plan.to_dict(include_sprints=True),
                "journey": build_journey_payload(tenant),
                "generated_count": len(plan.sprints),
                "message": "Plano de Transformação Digital gerado com sucesso.",
            }
        except Exception as exc:
            logger.exception("Falha na Gênese TD: %s", exc)
            db.session.rollback()
            tenant = db.session.get(Tenant, tenant_id)
            if tenant:
                set_journey_status(tenant, JOURNEY_ERRO_IA)
                _clear_genesis_phase(tenant)
                db.session.commit()
            raise

    def _build_survey_snapshot(self, tenant_id: uuid.UUID) -> dict[str, Any]:
        submission = self._latest_completed_submission(tenant_id)
        scores = maturity_scores_snapshot(submission) if submission else {}
        pdom_pres = scores.get("pdom_pres") or {}
        pdom_fut = scores.get("pdom_fut") or {}
        pdom_gap = scores.get("pdom_gap") or {}

        aggregates: dict[str, dict[str, list[float]]] = {
            domain: {"pres": [], "fut": [], "gap": []} for domain in TD_OFFICIAL_DOMAINS
        }

        keys = set(map(str, pdom_pres.keys())) | set(map(str, pdom_gap.keys())) | set(
            map(str, pdom_fut.keys())
        )
        for key in keys:
            td_domain = self._map_score_key_to_td(key)
            if not td_domain:
                continue
            pres = _coerce_float(pdom_pres.get(key))
            fut = _coerce_float(pdom_fut.get(key))
            gap = _coerce_float(pdom_gap.get(key))
            if gap is None and pres is not None and fut is not None:
                gap = fut - pres
            if pres is not None:
                aggregates[td_domain]["pres"].append(pres)
            if fut is not None:
                aggregates[td_domain]["fut"].append(fut)
            if gap is not None:
                aggregates[td_domain]["gap"].append(gap)

        domains: list[dict[str, Any]] = []
        for domain in TD_OFFICIAL_DOMAINS:
            bucket = aggregates[domain]
            avg_pres = (
                sum(bucket["pres"]) / len(bucket["pres"]) if bucket["pres"] else None
            )
            avg_fut = sum(bucket["fut"]) / len(bucket["fut"]) if bucket["fut"] else None
            avg_gap = sum(bucket["gap"]) / len(bucket["gap"]) if bucket["gap"] else None
            if avg_gap is None and avg_pres is not None and avg_fut is not None:
                avg_gap = avg_fut - avg_pres
            # Prioridade: maior gap; se empatar/ausente, menor score presente
            priority_score = avg_gap if avg_gap is not None else (
                (5.0 - avg_pres) if avg_pres is not None else 0.0
            )
            domains.append(
                {
                    "domain": domain,
                    "score": round(avg_pres, 2) if avg_pres is not None else None,
                    "future": round(avg_fut, 2) if avg_fut is not None else None,
                    "gap": round(avg_gap, 2) if avg_gap is not None else None,
                    "priority_score": round(float(priority_score), 2),
                }
            )

        domains_sorted = sorted(
            domains,
            key=lambda d: (
                -(d["priority_score"] or 0),
                d["score"] if d["score"] is not None else 99,
            ),
        )
        top_gap_domains = [d["domain"] for d in domains_sorted[:2]]

        return {
            "domains": domains,
            "top_gaps": domains_sorted[:5],
            "priority_domains": top_gap_domains,
            "pdom_pres": pdom_pres,
            "pdom_fut": pdom_fut,
            "pdom_gap": pdom_gap,
            "submission_id": str(submission.id) if submission else None,
        }

    def _map_score_key_to_td(self, key: str) -> str | None:
        raw = str(key).strip()
        if raw.isdigit():
            canon = LEGACY_DOMAIN_ID_TO_KEY.get(int(raw))
            if canon:
                return ASSESSMENT_DOMAIN_TO_TD.get(canon)
        lower = raw.lower()
        if lower in ASSESSMENT_DOMAIN_TO_TD:
            return ASSESSMENT_DOMAIN_TO_TD[lower]
        # nome PT do assessment
        for canon, name in DOMAIN_NAMES_PT.items():
            if name.lower() == lower:
                return ASSESSMENT_DOMAIN_TO_TD.get(canon)
        return resolve_td_domain(raw)

    def _gemba_facts(self, tenant_id: uuid.UUID) -> dict[str, Any]:
        raw = self._collect_gemba_impediments()
        if isinstance(raw, dict) and "has_occurrences" in raw:
            return raw
        if isinstance(raw, list):
            if not raw:
                return {
                    "has_occurrences": False,
                    "summary": EMPTY_GEMBA_NOTE,
                    "occurrences": [],
                    "total": 0,
                    "primary_cause": None,
                    "period_days": 30,
                    "profile": None,
                    "title": None,
                }
            return {
                "has_occurrences": True,
                "summary": str(raw[0].get("impediment_details") or "ocorrências do canteiro"),
                "occurrences": raw,
                "impediments": raw,
                "total": len(raw),
                "primary_cause": raw[0].get("impediment_details"),
                "period_days": 30,
                "profile": "canteiro",
                "title": f"Reduzir impeditivos do canteiro — {raw[0].get('impediment_details') or 'ocorrências'}",
            }
        return collect_gemba_facts(tenant_id)

    def _collect_gemba_impediments(self) -> dict[str, Any]:
        return collect_gemba_facts(self._tenant_id())

    def _build_prompt(
        self,
        tenant: Tenant,
        survey_snapshot: dict[str, Any],
        facts: dict[str, Any] | list[dict[str, Any]],
        block_candidates: list[dict[str, Any]],
        *,
        urgency_scale: bool = False,
        sustain: list[dict[str, Any]] | None = None,
        watch: list[dict[str, Any]] | None = None,
    ) -> str:
        if isinstance(facts, list):
            facts = {
                "has_occurrences": bool(facts),
                "summary": EMPTY_GEMBA_NOTE if not facts else "ocorrências do gemba",
                "occurrences": facts,
            }
        context = tenant.context_data or {}
        catalog = format_block_catalog_for_prompt(
            block_candidates,
            urgency_scale=urgency_scale,
            sustain=sustain,
            watch=watch,
        )
        distance_word = "quadrante urgência × prática" if urgency_scale else "gap F−P"
        if facts.get("recurrent"):
            gemba_rule = (
                "Há ocorrência recorrente do gemba. A sprint de gemba já será montada pelo sistema; "
                "não invente outra e não troque o bloco."
            )
        elif facts.get("has_occurrences"):
            gemba_rule = (
                "Há ocorrência isolada do gemba, abaixo do limiar. Não crie sprint de gemba."
            )
        else:
            gemba_rule = "Não há ocorrências do gemba no período. Não crie sprint de gemba e não invente impeditivo."
        sector = self._framework_sector_label(survey_snapshot, block_candidates)
        vocabulary = str(
            survey_snapshot.get("instrucao_vocabulario")
            or "Responda em português do Brasil."
        )
        forbidden = survey_snapshot.get("termos_proibidos") or []
        forbidden_note = (
            "Não use no título estas palavras: " + ", ".join(str(term) for term in forbidden) + "."
            if forbidden
            else ""
        )
        swaps_note = format_preferred_swaps(survey_snapshot.get("trocas_preferidas"))
        sustain_note = ""
        if urgency_scale and sustain:
            sustain_note = (
                "Os pontos a sustentar podem aparecer na justificativa. Eles não são sprint.\n"
            )
        return f"""{TD_GENESIS_SYSTEM_CONTRACT}

ORGANIZAÇÃO: {tenant.name}
SETOR DO FRAMEWORK: {sector or "não informado"}
{vocabulary}

PRIORIDADE: siga a ordem do catálogo abaixo. Cada linha é um par dimensão × domínio do próprio framework, ordenado pela {distance_word}. O campo area_tematica só classifica a sprint e não define a ordem.

{catalog}

OCORRÊNCIAS DO GEMBA (últimos 30 dias):
{json.dumps({"resumo": facts.get("summary"), "ocorrencias": (facts.get("occurrences") or [])[:25]}, ensure_ascii=False, indent=2)}

CONTEXTO DA ORGANIZAÇÃO:
{json.dumps({k: context.get(k) for k in ("dados_mercado", "dados_clientes", "clima_organizacional", "mercado_resumo", "dados_etnograficos", "clima_resumo") if context.get(k)}, ensure_ascii=False, indent=2)}

COMO PRIORIZAR: Siga a ordem do catálogo ({distance_word}). Use o contexto e, quando houver, uma fala da escola. A justificativa cita no máximo uma fala, entre aspas. Não repita a mesma abertura entre desafios. Não escreva nota com casa decimal: diga "a prática ainda é inicial" ou "a escola marcou como urgente".

RACIOCÍNIO OBRIGATÓRIO POR SPRINT: Preencha primeiro _analise_gap, _analise_gemba e _analise_contexto. Eles sustentam o parágrafo final de justificativa_baseada_no_relatorio.

SCHEMA DE SAÍDA (um único objeto JSON):
{json.dumps(TD_GENESIS_OUTPUT_SCHEMA, ensure_ascii=False, indent=2)}

REGRAS ADICIONAIS:
- Enriqueça os blocos do catálogo com {distance_word} positiva, começando pela maior.
- Cada sprint precisa de um id_bloc que exista no catálogo. Não invente bloco.
- Preencha _analise_gap, _analise_gemba e _analise_contexto antes da justificativa. A justificativa é um parágrafo só, sem tópicos.
- {gemba_rule}
- {sustain_note}{vocabulary}
- {forbidden_note}
- {swaps_note}
- Saída: somente JSON válido, sem markdown.
- Escreva uma iniciativa para cada bloco do catálogo. As 5 primeiras pela ordem de importância vão ao quadro; o restante fica no backlog.
- Cada campo de texto tem no máximo 400 caracteres. criteria_dod.required tem no máximo 4 itens. atividades_taticas tem no máximo 4 itens.
- Feche o objeto JSON. Não continue escrevendo depois da última sprint.
- O título do desafio tem até 70 caracteres, verbo no infinitivo e a língua de quem vive o setor. O nome do bloco não é o título; ele fica como método.
- A justificativa não começa com o mesmo molde dos outros desafios e não traz número com casa decimal.
"""

    def _normalize_sprints(
        self,
        ai_payload: dict[str, Any],
        survey_snapshot: dict[str, Any],
        impediments: list[dict[str, Any]],
        block_candidates: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        raw_list = ai_payload.get("sprints")
        if not isinstance(raw_list, list):
            raw_list = ai_payload.get("roadmap_estrategico") or []
        if not isinstance(raw_list, list):
            raw_list = []

        ai_by_block = {}
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            block_id = parse_block_id(
                item.get("id_bloc") or item.get("framework_block_id") or item.get("id_bloco")
            )
            if block_id:
                ai_by_block[block_id] = item

        facts = impediments if isinstance(impediments, dict) else {
            "has_occurrences": bool(impediments),
            "summary": EMPTY_GEMBA_NOTE,
            "title": None,
            "primary_cause": None,
        }
        if block_candidates:
            normalized = [
                self._sprint_from_block_candidate(
                    candidate,
                    ai_by_block.get(candidate["framework_block_id"]),
                    rank=index + 1,
                    forbidden=list(survey_snapshot.get("termos_proibidos") or []),
                )
                for index, candidate in enumerate(block_candidates)
            ]
        elif survey_snapshot.get("sem_sprint_de_framework"):
            normalized = []
        else:
            mark_fallback()
            priority_domains = list(survey_snapshot.get("priority_domains") or [])
            normalized = self._fallback_sprints(survey_snapshot, facts, priority_domains)

        for sprint in normalized:
            sprint["gemba_driven"] = False
            payload = sprint.get("goals_payload") or {}
            payload["gemba_driven"] = False
            sprint["goals_payload"] = payload
            if sprint.get("origin_type") == TdOriginType.KAIZEN_EMERGENT.value:
                sprint["origin_type"] = TdOriginType.BASELINE.value
        if facts.get("recurrent"):
            gemba, reason = self._build_gemba_sprint(facts, block_candidates, survey_snapshot)
            if gemba:
                block_id = str(gemba.get("framework_block_id") or "")
                existing = next(
                    (
                        sprint
                        for sprint in normalized
                        if block_id and str(sprint.get("framework_block_id") or "") == block_id
                    ),
                    None,
                )
                if existing:
                    existing.update(
                        {
                            "title": gemba["title"],
                            "description": gemba.get("description"),
                            "gemba_driven": True,
                            "origin_type": gemba["origin_type"],
                            "goals_payload": gemba["goals_payload"],
                            "gap_fp": gemba.get("gap_fp"),
                        }
                    )
                else:
                    normalized.append(gemba)
                survey_snapshot["gemba_bloco_escolha"] = reason

        urgency_scale = survey_snapshot.get("escala_futuro") == "urgencia"
        gemba_items = [sprint for sprint in normalized if sprint.get("gemba_driven")]
        ranked_items = [sprint for sprint in normalized if not sprint.get("gemba_driven")]
        if urgency_scale:
            rows = []
            for sprint in ranked_items:
                goals = sprint.get("goals_payload") or {}
                rows.append(
                    {
                        **sprint,
                        "quadrante": goals.get("quadrante") or sprint.get("quadrante"),
                        "urgencia": goals.get("score_futuro") if goals.get("score_futuro") is not None else sprint.get("score_futuro"),
                        "presente": goals.get("score_presente") if goals.get("score_presente") is not None else sprint.get("score_presente"),
                        "score_futuro": goals.get("score_futuro") if goals.get("score_futuro") is not None else sprint.get("score_futuro"),
                        "score_presente": goals.get("score_presente") if goals.get("score_presente") is not None else sprint.get("score_presente"),
                        "dimension_num": goals.get("dimension_num") or sprint.get("dimension_num") or 0,
                        "domain_name": goals.get("domain_name") or sprint.get("domain_name") or "",
                    }
                )
            threshold = float(survey_snapshot.get("limiar_urgencia") or urgency_threshold_for(survey_snapshot.get("framework_id")))
            annotated = annotate_priority(rows, threshold=threshold)
            ranked_items = []
            for row in annotated:
                sprint = {key: row[key] for key in row if key not in {"urgencia", "presente"}}
                goals = dict(sprint.get("goals_payload") or {})
                goals["priority_rank"] = row["priority_rank"]
                goals["priority_reason"] = row["priority_reason"]
                goals["urgencia"] = row.get("urgencia")
                goals["presente"] = row.get("presente")
                goals["quadrante"] = row.get("quadrante")
                sprint["goals_payload"] = goals
                sprint["priority_rank"] = row["priority_rank"]
                ranked_items.append(sprint)
        else:
            ranked_items.sort(
                key=lambda sprint: (
                    -(sprint.get("gap_fp") or 0),
                    sprint.get("priority_rank") or 999,
                )
            )
            for index, sprint in enumerate(ranked_items, start=1):
                sprint["priority_rank"] = index
                goals = dict(sprint.get("goals_payload") or {})
                goals["priority_rank"] = index
                goals["priority_reason"] = f"Nº {index}: posição pela distância entre o que se quer e a prática de hoje."
                sprint["goals_payload"] = goals
        normalized = ranked_items + gemba_items
        polish_justifications(normalized)
        report = scrub_manager_text(
            normalized,
            {
                "safe_swaps": survey_snapshot.get("trocas_seguras") or [],
                "manager_text_terms": survey_snapshot.get("termos_do_gestor") or [],
            },
        )
        survey_snapshot["trocas_de_jargao"] = report["trocas"]
        survey_snapshot["jargao_sem_troca"] = report["sem_troca"]
        glossary = {
            "preferred_swaps": survey_snapshot.get("trocas_preferidas") or [],
            "safe_swaps": survey_snapshot.get("trocas_seguras") or [],
        }
        for sprint in normalized:
            goals = sprint.setdefault("goals_payload", {})
            title = str(sprint.get("title") or "").strip()
            block_name = str(goals.get("name_bloc") or goals.get("metodo") or "").strip()
            if title and block_name and title == block_name:
                sprint["title"] = title[:1].upper() + title[1:]
            elif title:
                sprint["title"] = manager_sentence(title, glossary) or title
            if sprint.get("title"):
                goals["name_sprn"] = sprint["title"]
            if sprint.get("description"):
                sprint["description"] = manager_sentence(sprint.get("description"), glossary)
            for key in (
                "justificativa_baseada_no_relatorio",
                "objetivo",
                "desc_sprn",
                "como_poderiamos",
                "metrica_de_sucesso",
                "name_derv",
                "derv_defi",
            ):
                if goals.get(key):
                    goals[key] = manager_sentence(str(goals.get(key)), glossary)
        return normalized

    def _sprint_from_block_candidate(
        self,
        candidate: dict[str, Any],
        ai_item: dict[str, Any] | None,
        *,
        rank: int,
        forbidden: list[str] | None = None,
    ) -> dict[str, Any]:
        block_name = candidate.get("name_bloc") or "Bloco metodológico"
        ai_item = ai_item or {}
        title = accept_school_title(
            ai_item.get("nome_sprint") or ai_item.get("name_sprn"),
            block_name,
            forbidden,
        )

        origin = str(ai_item.get("origin_type") or TdOriginType.BASELINE.value).strip()
        gemba_driven = bool(ai_item.get("gemba_driven")) or origin == (
            TdOriginType.KAIZEN_EMERGENT.value
        )
        if gemba_driven:
            origin = TdOriginType.KAIZEN_EMERGENT.value

        dod = ai_item.get("criteria_dod") if isinstance(ai_item.get("criteria_dod"), dict) else {}
        if not dod:
            dod = candidate.get("criteria_dod") or {}
        required = dod.get("required") if isinstance(dod.get("required"), list) else []
        education = (
            dod.get("context_education") if isinstance(dod.get("context_education"), list) else []
        )

        domain = resolve_td_domain(
            read_area_tematica(ai_item) or read_area_tematica(candidate)
        ) or read_area_tematica(candidate)

        description = str(
            ai_item.get("descricao")
            or ai_item.get("desc_sprn")
            or ai_item.get("objetivo")
            or candidate.get("desc_bloc")
            or ""
        ).strip() or None

        goals_payload = {
            "name_sprn": title,
            "desc_sprn": description or "",
            "objetivo": str(ai_item.get("objetivo") or description or "").strip(),
            "derv_defi": str(
                ai_item.get("derv_defi") or candidate.get("derv_defi") or ""
            ).strip(),
            "derv_comp": str(
                ai_item.get("derv_comp") or candidate.get("derv_comp") or ""
            ).strip(),
            "criteria_dod": {
                "required": [str(x) for x in required],
                "context_education": [str(x) for x in education],
            },
            "atividades_taticas": [
                str(x) for x in (ai_item.get("atividades_taticas") or []) if str(x).strip()
            ],
            "swot_type": str(ai_item.get("swot_type") or "Fraqueza").strip(),
            "swot_justification": str(
                ai_item.get("swot_justification")
                or ai_item.get("justificativa_baseada_no_relatorio")
                or ""
            ).strip(),
            "week_sprn": int(ai_item.get("week_sprn") or 2),
            "targv_sprn": int(ai_item.get("targv_sprn") or 10),
            "realv_sprn": 0,
            "metrics_scores": ai_item.get("metrics_scores")
            if isinstance(ai_item.get("metrics_scores"), dict)
            else {},
            "_analise_gap": str(ai_item.get("_analise_gap") or "").strip(),
            "_analise_gemba": str(ai_item.get("_analise_gemba") or "").strip(),
            "_analise_contexto": str(ai_item.get("_analise_contexto") or "").strip(),
            "justificativa_baseada_no_relatorio": str(
                ai_item.get("justificativa_baseada_no_relatorio") or ""
            ).strip(),
            "onda": str(ai_item.get("onda") or "Onda 1 — Prioridade Gap").strip(),
            "gemba_driven": gemba_driven,
            "priority_rank": rank,
            "area_tematica": domain,
            "framework_block_id": candidate["framework_block_id"],
            "framework_deliverable_id": candidate.get("framework_deliverable_id"),
            "legacy_id_bloc": candidate.get("legacy_id_bloc"),
            "name_bloc": candidate.get("name_bloc"),
            "name_derv": candidate.get("name_derv"),
            "dimension_name": candidate.get("dimension_name"),
            "domain_name": candidate.get("domain_name"),
            "dimension_key": candidate.get("dimension_key"),
            "domain_key": candidate.get("domain_key"),
            "dimension_num": candidate.get("dimension_num"),
            "gap_fp": candidate.get("gap_fp"),
            "score_presente": candidate.get("score_presente"),
            "score_futuro": candidate.get("score_futuro"),
            "quadrante": candidate.get("quadrante"),
            "motivo": candidate.get("motivo"),
            "metodo": block_name,
            "falas": candidate.get("falas") or [],
            "como_poderiamos": str(ai_item.get("como_poderiamos") or "").strip(),
            "metrica_de_sucesso": str(ai_item.get("metrica_de_sucesso") or "").strip(),
        }

        return {
            "title": title,
            "description": description,
            "area_tematica": domain,
            "origin_type": origin,
            "gemba_driven": gemba_driven,
            "priority_rank": rank,
            "gap_fp": candidate.get("gap_fp"),
            "quadrante": candidate.get("quadrante"),
            "dimension_key": candidate.get("dimension_key"),
            "dimension_name": candidate.get("dimension_name"),
            "framework_block_id": candidate["framework_block_id"],
            "framework_deliverable_id": candidate.get("framework_deliverable_id"),
            "goals_payload": goals_payload,
        }

    def _fallback_sprints(
        self,
        survey_snapshot: dict[str, Any],
        impediments: list[dict[str, Any]],
        priority_domains: list[str],
    ) -> list[dict[str, Any]]:
        sprints: list[dict[str, Any]] = []
        for i, domain in enumerate(priority_domains[:2]):
            for j in range(2 if i == 0 else 1):
                rank = len(sprints) + 1
                title = f"Fechar Gap — {domain} (Prioridade {rank})"
                sprints.append(
                    {
                        "title": title,
                        "description": f"Sprint baseline para elevar maturidade em {domain}.",
                        "area_tematica": domain,
                        "origin_type": TdOriginType.BASELINE.value,
                        "gemba_driven": False,
                        "priority_rank": rank,
                        "goals_payload": self._default_goals(
                            title=title,
                            domain=domain,
                            objetivo=f"Reduzir o gap do domínio {domain}.",
                            rank=rank,
                            gemba=False,
                        ),
                    }
                )
        gemba, _reason = self._build_gemba_sprint(impediments if isinstance(impediments, dict) else {"has_occurrences": bool(impediments)}, [], survey_snapshot)
        if gemba:
            sprints.append(gemba)
        for domain in TD_OFFICIAL_DOMAINS:
            if len(sprints) >= 6:
                break
            if domain in priority_domains:
                continue
            rank = len(sprints) + 1
            title = f"Roadmap — {domain}"
            sprints.append(
                {
                    "title": title,
                    "description": f"Iniciativa estruturante no domínio {domain}.",
                    "area_tematica": domain,
                    "origin_type": TdOriginType.BASELINE.value,
                    "gemba_driven": False,
                    "priority_rank": rank,
                    "goals_payload": self._default_goals(
                        title=title,
                        domain=domain,
                        objetivo=f"Avançar capacidade digital em {domain}.",
                        rank=rank,
                        gemba=False,
                    ),
                }
            )
        return sprints

    def _build_gemba_sprint(
        self,
        facts: dict[str, Any],
        block_candidates: list[dict[str, Any]],
        survey_snapshot: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        if not facts.get("recurrent"):
            return None, ""
        detail = str(facts.get("summary") or "")[:400]
        title = str(facts.get("title") or "Entender a ocorrência recorrente do gemba")[:255]
        key_result, block = self._gemba_kr_and_block(facts)
        candidate = None
        reason = "A sprint de gemba ficou sem bloco do framework: o resultado-chave operacional não aponta um bloco."
        if block is not None:
            block_id = str(block.id)
            candidate = next(
                (item for item in block_candidates if item.get("framework_block_id") == block_id),
                None,
            )
            if candidate is None:
                candidate = self._candidate_from_block(block)
            reason = (
                f"Bloco «{block.name_bloc}» veio do resultado-chave operacional "
                f"({facts.get('metric_key') or 'sem métrica'})."
            )
        if candidate:
            sprint = self._sprint_from_block_candidate(candidate, None, rank=999)
            sprint["gemba_driven"] = True
            sprint["origin_type"] = TdOriginType.KAIZEN_EMERGENT.value
            sprint["title"] = title
            sprint["description"] = detail
            sprint["goals_payload"]["gemba_driven"] = True
            sprint["goals_payload"]["name_sprn"] = title
            sprint["goals_payload"]["desc_sprn"] = detail
            sprint["goals_payload"]["objetivo"] = detail
            sprint["goals_payload"]["onda"] = "Gemba — Causa Raiz"
            sprint["goals_payload"]["swot_justification"] = detail
            sprint["gap_fp"] = candidate.get("gap_fp") or 0
            sprint["goals_payload"]["gap_fp"] = sprint["gap_fp"]
            sprint["goals_payload"]["metric_key"] = facts.get("metric_key")
            sprint["goals_payload"]["metodo"] = candidate.get("name_bloc")
            if key_result is not None:
                sprint["linked_kr_id"] = str(key_result.id)
                sprint["goals_payload"]["linked_kr_id"] = str(key_result.id)
            survey_snapshot["gemba_bloco_escolha"] = reason
            return sprint, reason

        priority_domains = list(survey_snapshot.get("priority_domains") or ["Processos"])
        legacy = self._build_gemba_sprint_legacy(facts, priority_domains)
        if legacy is None:
            return None, reason
        legacy["goals_payload"]["metric_key"] = facts.get("metric_key")
        if key_result is not None:
            legacy["linked_kr_id"] = str(key_result.id)
            legacy["goals_payload"]["linked_kr_id"] = str(key_result.id)
        survey_snapshot["gemba_bloco_escolha"] = reason
        return legacy, reason

    def _gemba_kr_and_block(self, facts: dict[str, Any]) -> tuple[Any, Any]:
        metric = facts.get("metric_key")
        if not metric:
            return None, None
        key_result = OkrKeyResult.query.filter_by(
            tenant_id=self._tenant_id(), metric_key=str(metric)
        ).first()
        if key_result is None or key_result.framework_block_id is None:
            return key_result, None
        return key_result, db.session.get(FrameworkBlock, key_result.framework_block_id)

    def _candidate_from_block(self, block: FrameworkBlock) -> dict[str, Any]:
        from app.database.models import FrameworkDimension, FrameworkDomain

        dimension = (
            db.session.get(FrameworkDimension, block.dimension_id) if block.dimension_id else None
        )
        domain = db.session.get(FrameworkDomain, block.domain_id) if block.domain_id else None
        return {
            "framework_block_id": str(block.id),
            "name_bloc": block.name_bloc,
            "desc_bloc": block.desc_bloc,
            "dimension_name": dimension.name_dime if dimension else None,
            "domain_name": domain.name_doma if domain else None,
            "dimension_key": dimension.dimension_key if dimension else None,
            "domain_key": domain.domain_key if domain else None,
            "dimension_num": dimension.legacy_id_dime if dimension else 0,
            "area_tematica": "Processos",
            "gap_fp": 0,
            "score_presente": None,
            "score_futuro": None,
            "criteria_dod": {},
        }

    def _build_gemba_sprint_legacy(
        self, facts: dict[str, Any], priority_domains: list[str]
    ) -> dict[str, Any] | None:
        if not facts.get("recurrent"):
            return None
        domain = "Processos" if "Processos" in TD_OFFICIAL_DOMAINS_SET else (
            priority_domains[0] if priority_domains else "Processos"
        )
        detail = str(facts.get("summary") or "")[:400]
        title = str(facts.get("title") or "Tratar a causa mais frequente do gemba")[:255]
        return {
            "title": title,
            "description": f"Sprint estrutural contra impeditivos recorrentes: {detail}",
            "area_tematica": domain,
            "origin_type": TdOriginType.KAIZEN_EMERGENT.value,
            "gemba_driven": True,
            "priority_rank": 4,
            "goals_payload": self._default_goals(
                title=title,
                domain=domain,
                objetivo="Padronizar contenção e prevenção das falhas operacionais recorrentes.",
                rank=4,
                gemba=True,
                swot_justification=detail,
            ),
        }

    def _default_goals(
        self,
        *,
        title: str,
        domain: str,
        objetivo: str,
        rank: int,
        gemba: bool,
        swot_justification: str = "",
    ) -> dict[str, Any]:
        return {
            "name_sprn": title,
            "desc_sprn": objetivo,
            "objetivo": objetivo,
            "derv_defi": f"Entregável verificável de melhoria em {domain}.",
            "derv_comp": "Facilitação Lean, leitura de indicadores e padronização operacional.",
            "criteria_dod": {
                "required": [
                    "Causa raiz documentada",
                    "Padrão operacional atualizado",
                    "Evidência de aderência no Gemba",
                ],
                "context_education": [
                    "Time capacitado no novo padrão",
                ],
            },
            "atividades_taticas": [
                "Mapear falhas recorrentes",
                "Definir contenção e prevenção",
                "Validar no Gemba",
            ],
            "swot_type": "Fraqueza",
            "swot_justification": swot_justification or objetivo,
            "week_sprn": 2,
            "targv_sprn": 10,
            "realv_sprn": 0,
            "metrics_scores": {},
            "_analise_gap": "",
            "_analise_gemba": "",
            "_analise_contexto": "",
            "justificativa_baseada_no_relatorio": objetivo,
            "onda": "Gemba — Causa Raiz" if gemba else "Onda 1 — Prioridade Gap",
            "gemba_driven": gemba,
            "priority_rank": rank,
            "area_tematica": domain,
        }

    def _materialize_plan(
        self,
        *,
        tenant_id: uuid.UUID,
        survey_snapshot: dict[str, Any],
        sprints_raw: list[dict[str, Any]],
        ai_payload: dict[str, Any],
    ) -> TdPlan:
        # Desativa planos anteriores
        previous = TdPlan.query.filter_by(tenant_id=tenant_id, is_active=True).all()
        for plan in previous:
            plan.is_active = False

        snapshot = dict(survey_snapshot)
        kept_ids, replaced_ids, kept_blocks = self._split_previous_sprints(previous)
        ordered = sorted(sprints_raw, key=lambda s: s.get("priority_rank") or 999)
        had_gemba = any(item.get("gemba_driven") for item in ordered)
        ordered = [
            item
            for item in ordered
            if not item.get("framework_block_id")
            or str(item.get("framework_block_id")) not in kept_blocks
        ]
        if had_gemba and not any(item.get("gemba_driven") for item in ordered):
            snapshot["gemba_bloco_escolha"] = (
                "O resultado-chave deste gemba já tem um desafio em andamento."
            )
        use_matrix = snapshot.get("escala_futuro") == "urgencia"
        recommended_ids = {
            id(item)
            for item in pick_recommended(
                [item for item in ordered if not item.get("gemba_driven")]
            )
        } if use_matrix else set()
        board_slots = 0
        recommended = 0
        backlog_reserve: list[dict[str, Any]] = []

        for item in ordered:
            goals = item.setdefault("goals_payload", {})
            if item.get("gemba_driven"):
                item["_stage"] = TdKanbanStage.KAIZEN_ENTRADA.value
                goals["recomendada_onda1"] = False
            elif board_slots < TD_BOARD_SLOT_COUNT:
                item["_stage"] = TdKanbanStage.PLANEJADA.value
                if use_matrix:
                    goals["recomendada_onda1"] = id(item) in recommended_ids
                elif recommended < TD_GENESE_ONDA1_ATIVAS:
                    goals["recomendada_onda1"] = True
                    recommended += 1
                else:
                    goals["recomendada_onda1"] = False
                board_slots += 1
            else:
                item["_stage"] = TdKanbanStage.BACKLOG.value
                goals["recomendada_onda1"] = False
                backlog_reserve.append(
                    {
                        "title": item.get("title"),
                        "framework_block_id": item.get("framework_block_id"),
                        "dimension_name": (item.get("goals_payload") or {}).get("dimension_name"),
                        "domain_name": (item.get("goals_payload") or {}).get("domain_name"),
                        "gap_fp": item.get("gap_fp"),
                    }
                )

        snapshot["ai_meta"] = {
            "sprint_count": len(ordered),
            "kanban_count": sum(1 for item in ordered if item.get("_stage") == TdKanbanStage.PLANEJADA.value),
            "backlog_count": sum(1 for item in ordered if item.get("_stage") == TdKanbanStage.BACKLOG.value),
            "priority_domains": survey_snapshot.get("priority_domains"),
        }
        if backlog_reserve:
            snapshot["backlog_geral_relatorio"] = backlog_reserve
        if isinstance(ai_payload.get("relatorio_inteligencia"), dict):
            snapshot["relatorio_inteligencia"] = ai_payload["relatorio_inteligencia"]

        plan = TdPlan(
            tenant_id=tenant_id,
            survey_snapshot=snapshot,
            is_active=True,
        )
        db.session.add(plan)
        db.session.flush()

        for sprint_id in replaced_ids:
            row = db.session.get(TdSprint, sprint_id)
            if row is not None:
                db.session.delete(row)
        for sprint_id in kept_ids:
            row = db.session.get(TdSprint, sprint_id)
            if row is not None:
                row.plan_id = plan.id
        self._refresh_kept_sprints(kept_ids, snapshot)

        ordered = sorted(ordered, key=lambda s: s.get("priority_rank") or 999)
        for index, item in enumerate(ordered):
            stage = item.pop("_stage", None) or self._stage_for_rank(index, item)
            goals = dict(item["goals_payload"])
            goals["ordr_sprn"] = index + 1
            goals["stat_sprn"] = self._panel_status_for_stage(stage)

            block_uuid = None
            derv_uuid = None
            raw_block = item.get("framework_block_id")
            raw_derv = item.get("framework_deliverable_id")
            if raw_block:
                try:
                    block_uuid = uuid.UUID(str(raw_block))
                except (TypeError, ValueError):
                    block_uuid = None
            if raw_derv:
                try:
                    derv_uuid = uuid.UUID(str(raw_derv))
                except (TypeError, ValueError):
                    derv_uuid = None

            linked = item.get("linked_kr_id") or goals.get("linked_kr_id")
            linked_uuid = None
            if linked:
                try:
                    linked_uuid = uuid.UUID(str(linked))
                except (TypeError, ValueError):
                    linked_uuid = None
            sprint = TdSprint(
                tenant_id=tenant_id,
                plan_id=plan.id,
                title=item["title"],
                description=item.get("description"),
                area_tematica=read_area_tematica(item),
                origin_type=item["origin_type"],
                kanban_stage=stage,
                goals_payload=goals,
                framework_block_id=block_uuid,
                framework_deliverable_id=derv_uuid,
                gap_fp=item.get("gap_fp"),
                linked_kr_id=linked_uuid,
            )
            db.session.add(sprint)

        db.session.commit()
        db.session.refresh(plan)
        return plan

    @staticmethod
    def _stage_for_rank(index: int, item: dict[str, Any]) -> str:
        if item.get("gemba_driven") or item.get("origin_type") == TdOriginType.KAIZEN_EMERGENT.value:
            return TdKanbanStage.KAIZEN_ENTRADA.value
        if index < TD_BOARD_SLOT_COUNT:
            return TdKanbanStage.PLANEJADA.value
        return TdKanbanStage.BACKLOG.value

    @staticmethod
    def _panel_status_for_stage(stage: str) -> str:
        mapping = {
            TdKanbanStage.BACKLOG.value: "planejada_backlog",
            TdKanbanStage.KAIZEN_ENTRADA.value: "em_analise",
            TdKanbanStage.PLANEJADA.value: "planejada_backlog",
            TdKanbanStage.EXECUCAO.value: "em_andamento",
            TdKanbanStage.CONCLUIDA.value: "concluida",
        }
        return mapping.get(stage, "planejada_backlog")

    @staticmethod
    def _latest_completed_submission(tenant_id: uuid.UUID) -> AssessmentSubmission | None:
        return (
            AssessmentSubmission.query.filter_by(
                tenant_id=tenant_id,
                status="completed",
            )
            .order_by(
                AssessmentSubmission.evaluated_at.desc().nullslast(),
                AssessmentSubmission.created_at.desc(),
            )
            .first()
        )

    def _framework_sector_label(
        self,
        survey_snapshot: dict[str, Any],
        block_candidates: list[dict[str, Any]],
    ) -> str:
        del block_candidates
        submission_id = survey_snapshot.get("submission_id")
        if not submission_id:
            return ""
        try:
            submission = db.session.get(AssessmentSubmission, uuid.UUID(str(submission_id)))
        except (TypeError, ValueError):
            return ""
        if submission is None:
            return ""
        from app.database.models import Framework

        framework = db.session.get(Framework, submission.framework_id)
        if framework is None:
            return ""
        meta = framework.rules_metadata or {}
        return str(framework.industry or meta.get("sector") or "").strip()

    def _link_key_results(self, tenant_id: uuid.UUID, sprints: list[dict[str, Any]]) -> str | None:
        objectives = OkrObjective.query.filter_by(tenant_id=tenant_id).all()
        if not objectives:
            return "Objetivos ainda não definidos"
        rows: list[tuple[OkrKeyResult, str | None]] = []
        for objective in objectives:
            driver = objective.driver
            dimension_key = driver.dimension_key if driver else None
            for key_result in objective.key_results:
                rows.append((key_result, dimension_key))
        for sprint in sprints:
            goals = sprint.get("goals_payload") or {}
            if sprint.get("gemba_driven"):
                metric = goals.get("metric_key")
                match = next(
                    (key_result for key_result, _dimension in rows if metric and key_result.metric_key == metric),
                    None,
                )
                if match is not None:
                    sprint["linked_kr_id"] = str(match.id)
                    goals["linked_kr_id"] = str(match.id)
                    sprint["goals_payload"] = goals
                continue
            block_id = str(sprint.get("framework_block_id") or goals.get("framework_block_id") or "")
            domain_key = goals.get("domain_key")
            dimension_key = goals.get("dimension_key")
            match = next(
                (
                    key_result
                    for key_result, _dimension in rows
                    if key_result.framework_block_id and str(key_result.framework_block_id) == block_id
                ),
                None,
            )
            if match is None and domain_key and dimension_key:
                match = next(
                    (
                        key_result
                        for key_result, owner_dimension in rows
                        if owner_dimension == dimension_key
                        and key_result.domain_key
                        and key_result.domain_key == domain_key
                    ),
                    None,
                )
            if match is None and dimension_key:
                match = next(
                    (
                        key_result
                        for key_result, owner_dimension in rows
                        if owner_dimension == dimension_key and key_result.kr_type == "maturidade"
                    ),
                    None,
                )
            if match is not None:
                sprint["linked_kr_id"] = str(match.id)
                goals["linked_kr_id"] = str(match.id)
                sprint["goals_payload"] = goals
        return None

    def _split_previous_sprints(
        self, previous: list[TdPlan]
    ) -> tuple[list[uuid.UUID], list[uuid.UUID], set[str]]:
        kept_ids: list[uuid.UUID] = []
        replaced_ids: list[uuid.UUID] = []
        kept_blocks: set[str] = set()
        for plan in previous:
            for sprint in TdSprint.query.filter_by(plan_id=plan.id).all():
                if self._sprint_should_keep(sprint):
                    kept_ids.append(sprint.id)
                    if sprint.framework_block_id:
                        kept_blocks.add(str(sprint.framework_block_id))
                else:
                    replaced_ids.append(sprint.id)
        return kept_ids, replaced_ids, kept_blocks

    @staticmethod
    def _sprint_should_keep(sprint: TdSprint) -> bool:
        if sprint.kanban_stage in {
            TdKanbanStage.EXECUCAO.value,
            TdKanbanStage.CONCLUIDA.value,
        }:
            return True
        if sprint.atividades:
            return True
        goals = sprint.goals_payload or {}
        if goals.get("gestor_editou") or goals.get("exec_notes"):
            return True
        try:
            if float(goals.get("realv_sprn") or 0) > 0:
                return True
        except (TypeError, ValueError):
            pass
        if sprint.linked_kr_id and OkrCheckin.query.filter(
            OkrCheckin.ref_id == sprint.linked_kr_id,
            OkrCheckin.kind == "kr",
            OkrCheckin.source.is_distinct_from("diagnostico"),
        ).first():
            return True
        return False

    def _keys_from_block(self, sprint: TdSprint, goals: dict[str, Any]) -> dict[str, Any]:
        if not sprint.framework_block_id:
            return goals
        if goals.get("dimension_key") and goals.get("domain_key") and goals.get("metodo"):
            return goals
        block = db.session.get(FrameworkBlock, sprint.framework_block_id)
        if block is None:
            return goals
        from app.database.models import FrameworkDimension, FrameworkDomain

        dimension = db.session.get(FrameworkDimension, block.dimension_id) if block.dimension_id else None
        domain = db.session.get(FrameworkDomain, block.domain_id) if block.domain_id else None
        if dimension is not None and not goals.get("dimension_key"):
            goals["dimension_key"] = dimension.dimension_key
        if domain is not None and not goals.get("domain_key"):
            goals["domain_key"] = domain.domain_key
        if block.name_bloc:
            goals["metodo"] = goals.get("metodo") or block.name_bloc
            goals["name_bloc"] = goals.get("name_bloc") or block.name_bloc
        return goals

    def _refresh_kept_sprints(self, kept_ids: list[uuid.UUID], snapshot: dict[str, Any]) -> None:
        """Título e KR das sprints já em andamento, sem mexer na etapa nem no trabalho feito."""
        forbidden = list(snapshot.get("termos_proibidos") or [])
        pares = list(snapshot.get("pares") or [])
        for sprint_id in kept_ids:
            sprint = db.session.get(TdSprint, sprint_id)
            if sprint is None:
                continue
            goals = dict(sprint.goals_payload or {})
            goals = self._keys_from_block(sprint, goals)
            pair = next(
                (
                    row
                    for row in pares
                    if row.get("dimension_key") == goals.get("dimension_key")
                    and row.get("domain_key") == goals.get("domain_key")
                ),
                None,
            )
            if pair is not None and not goals.get("quadrante"):
                goals["quadrante"] = pair.get("quadrante")
                goals["motivo"] = pair.get("motivo")
                goals["score_presente"] = goals.get("score_presente") if goals.get("score_presente") is not None else pair.get("presente")
                goals["score_futuro"] = goals.get("score_futuro") if goals.get("score_futuro") is not None else pair.get("urgencia")
            title = sprint.title or ""
            technical = "[DIM" in title.upper() or "[TÁTICO" in title.upper() or "[TATICO" in title.upper()
            block_name = str(goals.get("name_bloc") or goals.get("metodo") or "")
            if technical:
                proposed = _plain_sprint_title(title, block_name or "Desafio")
                sprint.title = accept_school_title(proposed, block_name or proposed, forbidden)
                goals["name_sprn"] = sprint.title
                if block_name:
                    goals["metodo"] = block_name
            sprint.goals_payload = goals
            if sprint.linked_kr_id is None:
                payload = {
                    "framework_block_id": str(sprint.framework_block_id) if sprint.framework_block_id else "",
                    "goals_payload": goals,
                    "gemba_driven": bool(goals.get("gemba_driven")),
                }
                self._link_key_results(sprint.tenant_id, [payload])
                linked = payload.get("linked_kr_id")
                if linked:
                    try:
                        sprint.linked_kr_id = uuid.UUID(str(linked))
                    except (TypeError, ValueError):
                        sprint.linked_kr_id = None
                    goals["linked_kr_id"] = str(linked)
                    sprint.goals_payload = goals

    def _tenant_id(self) -> uuid.UUID:
        tenant_id = getattr(g, "tenant_id", None)
        if not tenant_id:
            raise PermissionError("Contexto de tenant ausente.")
        if isinstance(tenant_id, uuid.UUID):
            return tenant_id
        return uuid.UUID(str(tenant_id))
