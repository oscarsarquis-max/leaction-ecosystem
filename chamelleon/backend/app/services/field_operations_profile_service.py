"""Perfil de Campo — satélite, elementos acompanhados e catálogo de papéis por indústria.

Definido pelo sysadmin no Framework Builder ao editar um framework publicado.
Fonte de verdade pra app.core.professional_role_catalog quando presente
(com fallback pro dict hardcoded quando a indústria ainda não tem perfil definido).

O bloco ``gemba`` descreve o lugar onde o setor enxerga o trabalho. Só existe
para setor que tem aplicativo de origem. Educação e Construção trazem um padrão;
os demais setores devolvem None até o perfil gravar o bloco.
"""
from __future__ import annotations

import copy
import enum
from typing import Any

from app.database.models import Framework, db
from app.models.operational_models import IndustryType

FIELD_PROFILE_KEY = "field_operations_profile"
VALID_INDUSTRY_TYPES = tuple(t.value for t in IndustryType)
GEMBA_LEVELS = ("site", "point")
GEMBA_SCOPES = ("point_any", "site_category")
PLANNING_VIEWS = ("canteiro_semanal", "semana_escola")
PLANNING_MENU_LABELS = {
    "canteiro_semanal": "Planejamento semanal",
    "semana_escola": "Semana da escola",
}

# Padrão quando o perfil do setor ainda não gravou o bloco gemba.
_DEFAULT_GEMBA: dict[str, dict[str, Any]] = {
    "Educacao": {
        "level": "point",
        "point_kind": "turma",
        "site_label": "Escola",
        "point_label": "Turma",
        "point_label_plural": "Turmas",
        "control_unit_label": "escola",
        "recurrence": {"threshold": 2, "window_days": 7, "scope": "point_any"},
        "planning_view": "semana_escola",
        "planning_menu_label": "Semana da escola",
    },
    "Construcao": {
        "level": "site",
        "point_kind": None,
        "site_label": "Canteiro",
        "point_label": None,
        "point_label_plural": None,
        "control_unit_label": "canteiro",
        "recurrence": {"threshold": 3, "window_days": 14, "scope": "site_category"},
        "planning_view": "canteiro_semanal",
        "planning_menu_label": "Planejamento semanal",
    },
}


def canonical_industry(value: Any) -> str | None:
    if isinstance(value, enum.Enum):
        value = value.value
    text = str(value or "").strip()
    if not text:
        return None
    for member in IndustryType:
        if member.value.lower() == text.lower() or member.name.lower() == text.lower():
            return member.value
    lowered = text.lower()
    if lowered.startswith("constr"):
        return IndustryType.CONSTRUCAO.value
    if lowered.startswith("educ"):
        return IndustryType.EDUCACAO.value
    return None


def default_gemba_profile(industry_type: Any) -> dict[str, Any] | None:
    industry = canonical_industry(industry_type)
    if not industry or industry not in _DEFAULT_GEMBA:
        return None
    return copy.deepcopy(_DEFAULT_GEMBA[industry])


def _saved_field_profile(industry_type: str) -> dict[str, Any] | None:
    rows = Framework.query.filter(Framework.is_active.is_(True)).all()
    for framework in rows:
        profile = (framework.rules_metadata or {}).get(FIELD_PROFILE_KEY) or {}
        if canonical_industry(profile.get("industry_type")) == industry_type:
            return profile
    return None


def resolve_gemba_profile(industry_type: Any) -> dict[str, Any] | None:
    """Perfil de Gemba do setor. None quando o setor não tem aplicativo de origem."""
    industry = canonical_industry(industry_type)
    if not industry:
        return None
    saved = _saved_field_profile(industry)
    if saved and saved.get("gemba"):
        return _normalize_gemba(saved["gemba"], industry)
    return default_gemba_profile(industry)


def framework_industry(framework: Any) -> str | None:
    """Setor canônico de um framework. Não olha vínculo inativo."""
    if framework is None:
        return None
    industry = canonical_industry(getattr(framework, "industry", None))
    if industry:
        return industry
    metadata = getattr(framework, "rules_metadata", None) or {}
    industry = canonical_industry(metadata.get("sector"))
    if industry:
        return industry
    profile = metadata.get(FIELD_PROFILE_KEY) or {}
    if isinstance(profile, dict):
        return canonical_industry(profile.get("industry_type"))
    return None


def _sector_was_declared(framework: Any) -> bool:
    if framework is None:
        return False
    if str(getattr(framework, "industry", None) or "").strip():
        return True
    metadata = getattr(framework, "rules_metadata", None) or {}
    if str(metadata.get("sector") or "").strip():
        return True
    profile = metadata.get(FIELD_PROFILE_KEY) or {}
    return isinstance(profile, dict) and bool(str(profile.get("industry_type") or "").strip())


def gemba_for_tenant(tenant_id: Any) -> dict[str, Any] | None:
    """Gemba do setor ativo da empresa. Sem vínculo ativo, devolve None."""
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    if framework is None or not _sector_was_declared(framework):
        return None
    return resolve_gemba_profile(framework_industry(framework))


def gemba_for_site(site: Any) -> dict[str, Any] | None:
    """A unidade herda o gemba da empresa quando o setor ativo está declarado."""
    if site is None:
        return None
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(site.tenant_id)
    if framework is not None and _sector_was_declared(framework):
        return resolve_gemba_profile(framework_industry(framework))
    return resolve_gemba_profile(getattr(site, "industry_type", None))


def accepts_inove(site: Any) -> bool:
    profile = gemba_for_site(site)
    return (profile or {}).get("planning_view") == "semana_escola"


def assert_unit_matches_company(tenant_id: Any, industry_type: Any) -> None:
    """Recusa unidade cujo gemba não é o do setor ativo."""
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant

    framework = resolve_framework_for_tenant(tenant_id)
    if framework is None or not _sector_was_declared(framework):
        return
    company = gemba_for_tenant(tenant_id)
    requested = resolve_gemba_profile(industry_type)
    if (company or {}).get("planning_view") != (requested or {}).get("planning_view"):
        raise ValueError("O tipo da unidade precisa acompanhar o setor da empresa.")


def assert_inove_allowed(site: Any) -> None:
    if not accepts_inove(site):
        raise ValueError("Conectar ao inove4us só existe para empresa cujo gemba é a turma.")


def _normalize_gemba(raw: Any, industry_type: str | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("O bloco gemba precisa ser um objeto.")
    base = default_gemba_profile(industry_type) or {
        "level": "site",
        "point_kind": None,
        "site_label": "Unidade",
        "point_label": None,
        "point_label_plural": None,
        "control_unit_label": "unidade",
        "recurrence": {"threshold": 3, "window_days": 14, "scope": "site_category"},
        "planning_view": "canteiro_semanal",
        "planning_menu_label": "Planejamento semanal",
    }
    level = str(raw.get("level") or base["level"]).strip()
    if level not in GEMBA_LEVELS:
        raise ValueError("gemba.level deve ser site ou point.")
    point_kind = str(raw.get("point_kind") or "").strip() or None
    if level == "point" and not point_kind:
        point_kind = base.get("point_kind")
    if level == "point" and not point_kind:
        raise ValueError("Informe o tipo do ponto de Gemba.")
    if level != "point":
        point_kind = None

    incoming = raw.get("recurrence") if isinstance(raw.get("recurrence"), dict) else {}
    scope = str(incoming.get("scope") or base["recurrence"]["scope"]).strip()
    if scope not in GEMBA_SCOPES:
        raise ValueError("gemba.recurrence.scope deve ser point_any ou site_category.")
    try:
        threshold = int(incoming.get("threshold") or base["recurrence"]["threshold"])
        window_days = int(incoming.get("window_days") or base["recurrence"]["window_days"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Limiar e janela do Gemba precisam ser números.") from exc
    if threshold < 1 or window_days < 1:
        raise ValueError("Limiar e janela do Gemba precisam ser positivos.")

    def label(key: str, fallback: Any) -> str | None:
        text = str(raw.get(key) or "").strip()
        if text:
            return text
        fallback_text = str(fallback or "").strip()
        return fallback_text or None

    planning_view = str(raw.get("planning_view") or base.get("planning_view") or "").strip()
    if planning_view not in PLANNING_VIEWS:
        planning_view = str(base.get("planning_view") or "canteiro_semanal")
    menu_label = str(raw.get("planning_menu_label") or "").strip()
    if not menu_label:
        menu_label = PLANNING_MENU_LABELS[planning_view]

    return {
        "level": level,
        "point_kind": point_kind,
        "site_label": label("site_label", base.get("site_label")) or "Unidade",
        "point_label": label("point_label", base.get("point_label")),
        "point_label_plural": label("point_label_plural", base.get("point_label_plural")),
        "control_unit_label": label("control_unit_label", base.get("control_unit_label"))
        or "unidade",
        "recurrence": {
            "threshold": threshold,
            "window_days": window_days,
            "scope": scope,
        },
        "planning_view": planning_view,
        "planning_menu_label": menu_label,
    }


def _gemba_for_stored_profile(profile: dict[str, Any]) -> dict[str, Any] | None:
    industry = canonical_industry(profile.get("industry_type"))
    if profile.get("gemba"):
        return _normalize_gemba(profile["gemba"], industry)
    return default_gemba_profile(industry)


def get_field_operations_profile(framework_id: str) -> dict[str, Any]:
    framework = db.session.get(Framework, framework_id)
    if not framework:
        raise ValueError(f"Framework '{framework_id}' não encontrado.")
    profile = (framework.rules_metadata or {}).get(FIELD_PROFILE_KEY) or {}
    return {
        "industry_type": profile.get("industry_type"),
        "satellite_type": profile.get("satellite_type"),
        "tracked_elements": profile.get("tracked_elements") or [],
        "role_catalog": profile.get("role_catalog") or [],
        "gemba": _gemba_for_stored_profile(profile),
    }


def update_field_operations_profile(framework_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    framework = db.session.get(Framework, framework_id)
    if not framework:
        raise ValueError(f"Framework '{framework_id}' não encontrado.")
    existing = (framework.rules_metadata or {}).get(FIELD_PROFILE_KEY) or {}

    industry_type = str(payload.get("industry_type") or "").strip() or None
    satellite_type = str(payload.get("satellite_type") or "").strip() or None
    tracked_elements_raw = payload.get("tracked_elements") or []
    role_catalog_raw = payload.get("role_catalog") or []

    has_content = bool(satellite_type or tracked_elements_raw or role_catalog_raw)
    if has_content and not industry_type:
        raise ValueError("Selecione a indústria antes de definir satélite, elementos ou papéis.")
    if industry_type and industry_type not in VALID_INDUSTRY_TYPES:
        raise ValueError(f"industry_type inválido. Use um de: {', '.join(VALID_INDUSTRY_TYPES)}")

    # Cada indústria só pode ter UM framework como referência operacional — evita
    # ambiguidade na resolução do catálogo de papéis (professional_role_catalog).
    if industry_type:
        others = Framework.query.filter(
            Framework.id != framework_id, Framework.is_active.is_(True)
        ).all()
        for other in others:
            other_profile = (other.rules_metadata or {}).get(FIELD_PROFILE_KEY) or {}
            if other_profile.get("industry_type") == industry_type:
                raise ValueError(
                    f"O framework '{other.name}' já é o Perfil de Campo da indústria "
                    f"'{industry_type}'. Cada indústria só pode ter um framework de referência."
                )

    tracked_elements = []
    for item in tracked_elements_raw:
        key = str(item.get("key") or "").strip()
        label = str(item.get("label") or "").strip()
        if not key or not label:
            continue
        tracked_elements.append(
            {
                "key": key,
                "label": label,
                "description": str(item.get("description") or "").strip() or None,
            }
        )

    role_catalog = []
    for item in role_catalog_raw:
        value = str(item.get("value") or "").strip()
        label = str(item.get("label") or value).strip()
        if not value:
            continue
        role_catalog.append({"value": value, "label": label})

    if "gemba" in payload:
        gemba_raw = payload.get("gemba")
        if gemba_raw in (None, "", {}):
            gemba = None
        else:
            if not satellite_type:
                raise ValueError(
                    "Gemba automático exige o aplicativo de origem do setor."
                )
            gemba = _normalize_gemba(gemba_raw, industry_type)
    else:
        gemba = existing.get("gemba")
        if gemba and not satellite_type:
            gemba = None

    profile = {
        "industry_type": industry_type,
        "satellite_type": satellite_type,
        "tracked_elements": tracked_elements,
        "role_catalog": role_catalog,
    }
    if gemba:
        profile["gemba"] = gemba
    framework.rules_metadata = {**(framework.rules_metadata or {}), FIELD_PROFILE_KEY: profile}
    db.session.commit()
    return get_field_operations_profile(framework_id)
