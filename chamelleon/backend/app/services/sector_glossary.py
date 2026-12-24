"""Glossário do setor para títulos e gemba. O framework pode sobrescrever em rules_metadata.sector_glossary."""

from __future__ import annotations

import copy
import unicodedata
from typing import Any

from app.services.field_operations_profile_service import canonical_industry

_DEFAULTS: dict[str, dict[str, Any]] = {
    "Educacao": {
        "vocabulary_instruction": (
            "Responda em português do Brasil, com o vocabulário da escola "
            "(turmas, professores, coordenação, aulas)."
        ),
        "forbidden_title_terms": [
            "mvp",
            "produto",
            "cliente",
            "mercado",
            "modelo de negócio",
            "modelo de negocio",
            "receita",
            "lead",
            "portal",
            "painel",
            "aplicativo",
            "sistema",
            "plataforma",
            "ferramenta",
            "toolkit",
        ],
        "stakeholders": ["alunos", "famílias", "professores"],
        "organization_label": "escola",
        "gemba_min_occurrences": 3,
        "gemba_min_share": 0.05,
        "gemba_metrics": {
            "interrupcao": "aulas_sem_interrupcao_pct",
            "substituicao": None,
            "ocorrencia": "ocorrencias_resolvidas_15d_pct",
        },
        "generic_causes": ["Aula interrompida", "Outro"],
        "investigation_titles": {
            "interrupcao": "Entender por que as aulas estão sendo interrompidas",
            "substituicao": "Entender por que as aulas estão sendo substituídas",
            "ocorrencia": "Entender por que as aulas estão sendo interrompidas",
        },
        "manager_text_terms": [
            "framework",
            "onboarding",
            "bloco",
            "sprint",
            "mvp",
            "big data",
            "produto",
            "cliente",
            "mercado",
            "lead",
            "modelo de negócio",
            "modelo de negocio",
        ],
        "preferred_swaps": [
            {"from": "modelo de negócio digital", "to": "forma de a escola criar e oferecer seus programas"},
            {"from": "modelo de negocio digital", "to": "forma de a escola criar e oferecer seus programas"},
            {"from": "referência no mercado", "to": "referência entre as escolas"},
            {"from": "referencia no mercado", "to": "referência entre as escolas"},
            {"from": "framework", "to": "estrutura ou método"},
            {"from": "onboarding", "to": "acolhimento"},
            {"from": "sprint", "to": "iniciativa"},
            {"from": "bloco do método", "to": "bloco de construção"},
            {"from": "bloco", "to": "bloco de construção"},
            {"from": "MVP", "to": "protótipo"},
            {"from": "big data", "to": "volume de dados da escola"},
            {"from": "produto", "to": "prática pedagógica"},
            {"from": "cliente", "to": "estudantes e famílias"},
            {"from": "mercado", "to": "realidade da escola"},
            {"from": "lead", "to": "família interessada"},
            {"from": "modelo de negócio", "to": "forma de a escola criar e oferecer seus programas"},
            {"from": "modelo de negocio", "to": "forma de a escola criar e oferecer seus programas"},
            {"from": "TD", "to": "transformação digital"},
            {"from": "Problem Validation Toolkit", "to": "pacote de validação de problemas"},
            {"from": "Pacote de Validação de Problemas", "to": "pacote de validação de problemas"},
        ],
        "domain_labels": {
            "ds": "Estratégia da escola",
            "bm": "Novas ofertas educacionais",
            "ic": "Inovação pedagógica",
            "dc": "Cultura de dados",
            "cc": "Colaboração",
            "dg": "Governança da escola",
            "dp": "Ferramentas da escola",
            "cap": "Competências da equipe",
            "dm": "Indicadores da escola",
        },
        "safe_swaps": [
            {"from": "este bloco", "to": "este bloco de construção"},
            {"from": "framework", "to": "estrutura"},
            {"from": "onboarding", "to": "acolhimento"},
            {"from": "sprint", "to": "iniciativa"},
        ],
    },
    "Construcao": {
        "vocabulary_instruction": (
            "Responda em português do Brasil, com o vocabulário do canteiro "
            "(equipe, frente de obra, prazo da semana)."
        ),
        "forbidden_title_terms": [
            "portal",
            "painel",
            "aplicativo",
            "sistema",
            "plataforma",
            "ferramenta",
            "toolkit",
        ],
        "stakeholders": ["clientes", "operadores", "equipe da obra"],
        "organization_label": "empresa",
        "gemba_min_occurrences": 3,
        "gemba_min_share": 0.05,
        "gemba_metrics": {},
        "generic_causes": ["Impeditivo sem detalhe"],
        "investigation_titles": {
            "impeditivo": "Entender o impeditivo mais frequente do canteiro",
        },
        "manager_text_terms": [],
        "preferred_swaps": [],
        "safe_swaps": [],
    },
}

_EMPTY: dict[str, Any] = {
    "vocabulary_instruction": "Responda em português do Brasil.",
    "forbidden_title_terms": [
        "portal",
        "painel",
        "aplicativo",
        "sistema",
        "plataforma",
        "ferramenta",
        "toolkit",
    ],
    "stakeholders": ["quem a organização atende"],
    "organization_label": "organização",
    "gemba_min_occurrences": 3,
    "gemba_min_share": 0.05,
    "gemba_metrics": {},
    "generic_causes": [],
    "investigation_titles": {},
    "manager_text_terms": [],
    "preferred_swaps": [],
    "safe_swaps": [],
    "domain_labels": {},
}

_DEFAULTS["Industrial"] = {
    **copy.deepcopy(_EMPTY),
    "stakeholders": ["clientes", "operadores"],
    "organization_label": "empresa",
    "vocabulary_instruction": (
        "Responda em português do Brasil, com o vocabulário da operação "
        "(clientes, operadores, turno, prazo)."
    ),
}


def glossary_for_framework(framework: Any) -> dict[str, Any]:
    industry = None
    override: dict[str, Any] = {}
    if framework is not None:
        meta = getattr(framework, "rules_metadata", None) or {}
        industry = canonical_industry(getattr(framework, "industry", None)) or canonical_industry(
            meta.get("sector")
        )
        raw = meta.get("sector_glossary")
        if isinstance(raw, dict):
            override = raw
    base = copy.deepcopy(_DEFAULTS.get(industry or "", _EMPTY))
    for key, value in _EMPTY.items():
        base.setdefault(key, copy.deepcopy(value))
    for key, value in override.items():
        base[key] = value
    terms = list(base.get("forbidden_title_terms") or [])
    for extra in ("portal", "painel", "aplicativo", "sistema", "plataforma", "ferramenta", "toolkit"):
        if extra not in terms:
            terms.append(extra)
    base["forbidden_title_terms"] = terms
    return base


def glossary_for_tenant(tenant_id: Any) -> dict[str, Any]:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    return glossary_for_framework(resolve_framework_for_tenant(tenant_id))


def fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text or "")
    without = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    return without.lower()


def contains_forbidden(title: str, terms: list[str] | None) -> bool:
    folded = fold(title)
    for term in terms or []:
        token = fold(str(term)).strip()
        if token and token in folded:
            return True
    return False
