"""Catálogo de papéis funcionais — base (TD/Capacity) + extensões por indústria.

Fonte preferencial: Perfil de Campo (`field_operations_profile`) no Framework
publicado para aquela indústria. O dict hardcoded INDUSTRY_ROLE_CATALOG é
fallback quando a indústria ainda não tem perfil definido no Builder.
"""

from __future__ import annotations

from app.database.models import Framework
from app.models.capacity_models import PROFESSIONAL_ROLES
from app.models.operational_models import IndustryType

FIELD_PROFILE_KEY = "field_operations_profile"

# Fallback — usado só quando a indústria ainda não tem Perfil de Campo definido
# no Framework Builder. Construção começou aqui (Prompt 7); pode ser substituído
# a qualquer momento por um framework publicado com Perfil de Campo pra Construção,
# sem exigir mudança de código.
INDUSTRY_ROLE_CATALOG: dict[str, tuple[tuple[str, str], ...]] = {
    IndustryType.CONSTRUCAO.value: (
        ("Engenheiro", "Engenheiro"),
        ("Mestre_de_Obras", "Mestre de Obras / Gerente de Canteiro"),
    ),
}

BASE_ROLE_LABELS: dict[str, str] = {
    "PO": "Product Owner (PO)",
    "Scrum_Master": "Scrum Master",
    "Dev": "Dev",
    "QA": "QA",
    "Analista_TI": "Analista de TI",
    "Analista_Negocio": "Analista de Negócio",
    "Gerente_Projeto": "Gerente de Projeto",
    "Outro": "Outro",
}

# Papel no projeto, em linguagem de escola. O valor gravado continua o de ProfessionalRole.
EDUCATION_PROJECT_LABELS: dict[str, str] = {
    "PO": "Quem conduz a iniciativa",
    "Scrum_Master": "Facilitador",
    "Dev": "Executor",
    "QA": "Revisor de qualidade",
    "Analista_TI": "Especialista de TI",
    "Analista_Negocio": "Especialista pedagógico",
    "Gerente_Projeto": "Coordenação do projeto",
    "Outro": "Outro",
}

# Função na escola. Não substitui o papel no projeto.
EDUCATION_ROLES: tuple[tuple[str, str], ...] = (
    ("Professor", "Professor"),
    ("Coordenacao", "Coordenação"),
    ("Direcao", "Direção"),
    ("Secretaria", "Secretaria"),
    ("TI_Escola", "TI da escola"),
    ("Outro", "Outro"),
)

EDUCATION_ROLE_LABELS: dict[str, str] = dict(EDUCATION_ROLES)
# O que o prompt 51 gravou em `role` e que não é um papel de projeto.
SCHOOL_FUNCTION_VALUES = tuple(
    value for value, _label in EDUCATION_ROLES if value not in PROFESSIONAL_ROLES
)

# Papéis de TI que uma escola pode ter herdado. Continuam válidos na gravação
# e aparecem como "Outro" no Cockpit — não são convertidos.
IT_ROLE_VALUES = tuple(value for value in PROFESSIONAL_ROLES if value != "Outro")


def education_role_catalog() -> list[dict[str, str]]:
    """Papel no projeto, com o rótulo simples da educação."""
    return [
        {
            "value": value,
            "label": EDUCATION_PROJECT_LABELS.get(value, value),
            "group": "squad",
        }
        for value in PROFESSIONAL_ROLES
    ]


def education_valid_roles() -> tuple[str, ...]:
    """Papel no projeto. A função na escola fica em outro campo."""
    return PROFESSIONAL_ROLES


def school_function_catalog() -> list[dict[str, str]]:
    return [{"value": value, "label": label} for value, label in EDUCATION_ROLES]


def migrate_education_school_functions() -> int:
    """Tira a função da escola de `role` e devolve o papel de projeto Executor.

    Só mexe em empresa cujo gemba é turma. Construção não entra.
    `Outro` vale nos dois catálogos e não é convertido.
    """
    from app.database.models import db
    from app.models.capacity_models import Professional
    from app.services.field_operations_profile_service import gemba_for_tenant

    rows = Professional.query.filter(Professional.role.in_(list(SCHOOL_FUNCTION_VALUES))).all()
    school_tenants: dict[str, bool] = {}
    moved = 0
    for row in rows:
        key = str(row.tenant_id)
        if key not in school_tenants:
            profile = gemba_for_tenant(row.tenant_id)
            school_tenants[key] = (profile or {}).get("planning_view") == "semana_escola"
        if not school_tenants[key]:
            continue
        if not row.school_function:
            row.school_function = row.role
        row.role = "Dev"
        moved += 1
    if moved:
        db.session.commit()
    return moved


def _framework_role_catalog(industry_type: str) -> list[dict[str, str]] | None:
    """Catálogo definido pelo sysadmin (Perfil de Campo) pra essa indústria, se existir."""
    frameworks = Framework.query.filter_by(is_active=True).all()
    for framework in frameworks:
        profile = (framework.rules_metadata or {}).get(FIELD_PROFILE_KEY) or {}
        if profile.get("industry_type") == industry_type:
            roles = profile.get("role_catalog") or []
            if roles:
                return [
                    {"value": r["value"], "label": r.get("label", r["value"])}
                    for r in roles
                    if r.get("value")
                ]
    return None


def get_role_catalog(industry_types: set[str] | None = None) -> list[dict[str, str]]:
    catalog = [
        {"value": v, "label": BASE_ROLE_LABELS.get(v, v), "group": "squad"}
        for v in PROFESSIONAL_ROLES
    ]
    keys = set(INDUSTRY_ROLE_CATALOG.keys()) if industry_types is None else industry_types
    for key in keys:
        dynamic = _framework_role_catalog(key)
        source = (
            dynamic
            if dynamic is not None
            else [{"value": v, "label": l} for v, l in INDUSTRY_ROLE_CATALOG.get(key, ())]
        )
        for item in source:
            if not any(existing["value"] == item["value"] for existing in catalog):
                catalog.append({"value": item["value"], "label": item["label"], "group": key})
    return catalog


def get_valid_roles(industry_types: set[str] | None = None) -> tuple[str, ...]:
    return tuple(item["value"] for item in get_role_catalog(industry_types))
