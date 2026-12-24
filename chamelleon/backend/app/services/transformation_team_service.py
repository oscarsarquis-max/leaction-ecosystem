"""Time da transformação: quem conduz as iniciativas, no limite das licenças.

Não é o quadro de funcionários da escola. A função na escola e o papel no
projeto ficam em campos diferentes. Construção continua no Meu Time.
"""

from __future__ import annotations

from typing import Any

from app.core.professional_role_catalog import (
    EDUCATION_PROJECT_LABELS,
    EDUCATION_ROLE_LABELS,
    education_role_catalog,
    school_function_catalog,
)
from app.core.rbac.constants import ROLE_LED
from app.database.models import TenantUser
from app.models.capacity_models import PROFESSIONAL_LICENSE_LIMIT, Professional
from app.models.td_models import TdKanbanStage, TdSprint
from app.services.cockpit_school import _team
from app.services.school_profile_service import uses_school_screen

ACCESS_TEXT = {
    "Gestora": "Vê tudo da escola e decide: objetivos, roadmap, time e conexões.",
    "Colaborador": "Vê e atualiza as iniciativas e atividades em que está. Não muda objetivos nem o time.",
    "Sem acesso": "Ainda não entra no Chamelleon.",
}

ROLE_NOTES = (
    {
        "title": "Coordenação do projeto",
        "text": "Conduz a transformação na escola e decide prioridades com a direção.",
    },
    {
        "title": "Quem conduz a iniciativa",
        "text": "Responde por uma iniciativa do começo ao fim e diz o que é pronto.",
    },
    {
        "title": "Facilitador",
        "text": "Organiza o ritmo da equipe e remove o que trava o time.",
    },
    {
        "title": "Executor / Especialista",
        "text": "Faz as atividades das iniciativas; o especialista traz um saber técnico (TI, dados, pedagogia).",
    },
    {
        "title": "Acesso no Chamelleon",
        "text": "Gestora vê tudo e decide. Colaboradores veem e atualizam as iniciativas e atividades em que estão.",
    },
)


def get_transformation_team(tenant_id) -> dict[str, Any]:
    if not uses_school_screen(tenant_id):
        return {"screen": "professionals"}
    snapshot = _team(tenant_id, True)
    people = (
        Professional.query.filter(Professional.tenant_id == tenant_id, Professional.is_active.is_(True))
        .order_by(Professional.name.asc())
        .all()
    )
    roles = {
        member.user_id: member.role
        for member in TenantUser.query.filter(TenantUser.tenant_id == tenant_id).all()
    }
    by_id = {}
    for bucket in snapshot["roles"]:
        for person in bucket["people"]:
            by_id[person["id"]] = person
    roster = []
    for person in people:
        current = by_id.get(str(person.id), {})
        access = _access(roles.get(person.user_id) if person.user_id else None)
        roster.append(
            {
                "id": str(person.id),
                "name": person.name,
                "email": person.email,
                "school_function": person.school_function,
                "school_function_label": EDUCATION_ROLE_LABELS.get(
                    person.school_function or "", person.school_function or "—"
                ),
                "role": person.role,
                "role_label": EDUCATION_PROJECT_LABELS.get(person.role, person.role or "Outro"),
                "status": current.get("status") or "Livre",
                "challenge_count": len(current.get("challenges") or []),
                "challenges": current.get("challenges") or [],
                "access": access,
                "access_text": ACCESS_TEXT[access],
                "can_resend_invite": access == "Colaborador",
            }
        )
    open_sprints = (
        TdSprint.query.filter(
            TdSprint.tenant_id == tenant_id,
            TdSprint.kanban_stage != TdKanbanStage.CONCLUIDA.value,
        )
        .order_by(TdSprint.title.asc())
        .all()
    )
    used = snapshot["licenses"]["used"]
    limit = snapshot["licenses"]["limit"] or PROFESSIONAL_LICENSE_LIMIT
    hint = snapshot["unstaffed_titles"][0] if snapshot["unstaffed_titles"] else None
    return {
        "screen": "team",
        "title": snapshot["title"],
        "licenses": {
            "used": used,
            "limit": limit,
            "label": f"{used} de {limit} licenças em uso",
            "at_limit": used >= limit,
        },
        "indicators": [
            {"label": "No time", "value": used, "hint": f"{used} de {limit} licenças do plano"},
            {
                "label": "Alocados em iniciativas",
                "value": snapshot["allocated"],
                "hint": "Em pelo menos uma iniciativa ativa",
            },
            {
                "label": "Sobrecarregados",
                "value": snapshot["overloaded"],
                "hint": "Em 3 ou mais iniciativas ao mesmo tempo",
            },
            {"label": "Livres", "value": snapshot["free"], "hint": "Pode entrar em uma iniciativa nova"},
            {
                "label": "Iniciativas sem quem conduza",
                "value": snapshot["unstaffed"],
                "hint": f"{hint} precisa de quem conduza" if hint else "Nenhuma iniciativa planejada sem quem conduza",
            },
        ],
        "roles": education_role_catalog(),
        "school_functions": school_function_catalog(),
        "people": roster,
        "open_sprints": [{"id": str(sprint.id), "title": sprint.title} for sprint in open_sprints],
        "notes": ROLE_NOTES,
    }


def _access(system_role: str | None) -> str:
    if not system_role:
        return "Sem acesso"
    if system_role == ROLE_LED:
        return "Gestora"
    return "Colaborador"
