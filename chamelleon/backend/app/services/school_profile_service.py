"""Ficha da escola: quem é, onde funciona e as turmas que o inove4us envia.

A tela só existe quando o gemba da empresa é turma. Construção continua no
cadastro organizacional.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm.attributes import flag_modified

from app.database.models import AssessmentSubmission, Framework, Tenant, db
from app.models.inove_inbound_models import InoveInboundEvent
from app.models.inove_sync_models import GembaLesson
from app.models.kaizen_models import GembaPoint
from app.models.operational_models import OperationalSite
from app.models.organization_models import OrganizationalUnit
from app.services.client_journey_service import (
    get_organization_profile,
    update_organization_profile,
)
from app.services.field_operations_profile_service import gemba_for_tenant
from app.services.inove_inbound_service import last_sync_at

SCHOOL_PROFILE_KEY = "school_profile"
_WINDOW_DAYS = 30
_ATTENTION_AT = 3
_PRIVATE_FIELDS = {
    "professor_nome",
    "professor_id",
    "aluno",
    "aluno_nome",
    "email",
    "nome_aluno",
}
_MONTHS = (
    "janeiro",
    "fevereiro",
    "março",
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


def uses_school_screen(tenant_id) -> bool:
    profile = gemba_for_tenant(tenant_id)
    return (profile or {}).get("planning_view") == "semana_escola"


def get_school_profile(tenant_id) -> dict[str, Any]:
    tenant = db.session.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError("Tenant não encontrado.")
    gemba = gemba_for_tenant(tenant_id)
    if not uses_school_screen(tenant_id):
        return {
            "screen": "organization",
            "planning_view": (gemba or {}).get("planning_view"),
        }
    org = get_organization_profile(tenant_id)
    settings = dict(tenant.settings or {})
    school = dict(settings.get(SCHOOL_PROFILE_KEY) or {})
    sites = OperationalSite.query.filter_by(tenant_id=tenant_id, is_active=True).all()
    points = GembaPoint.query.filter_by(tenant_id=tenant_id, kind="turma", is_active=True).all()
    since = date.today() - timedelta(days=_WINDOW_DAYS)
    lessons = (
        GembaLesson.query.filter(
            GembaLesson.tenant_id == tenant_id,
            GembaLesson.lesson_date >= since,
        ).all()
        if points
        else []
    )
    _remember_event_institution_name(tenant, settings, school, sites)
    connected = _connection(sites, school, points, lessons)
    return {
        "screen": "school",
        "planning_view": "semana_escola",
        "school": _card(tenant, org, school, gemba),
        "connection": connected,
        "events": _events(connected.get("institution_id")),
        "organizational_units_hidden": OrganizationalUnit.query.filter_by(
            tenant_id=tenant_id, is_active=True
        ).count(),
        "units": _units(sites, points, lessons),
        "classes": _classes(points, lessons),
        "filters": _filters(points),
    }


def update_school_profile(tenant_id, payload: dict[str, Any]) -> dict[str, Any]:
    if not uses_school_screen(tenant_id):
        raise ValueError("Esta empresa não usa a ficha da escola.")
    tenant = db.session.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError("Tenant não encontrado.")
    if "name" in payload:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("O nome da escola não pode ficar vazio.")
        tenant.name = name[:255]
    org_payload = {}
    for key in ("document", "address", "employee_count"):
        if key in payload:
            org_payload[key] = payload.get(key)
    settings = dict(tenant.settings or {})
    school = dict(settings.get(SCHOOL_PROFILE_KEY) or {})
    if "network" in payload:
        school["network"] = str(payload.get("network") or "").strip() or None
    if "stages" in payload:
        school["stages"] = str(payload.get("stages") or "").strip() or None
    if "student_count" in payload:
        raw = payload.get("student_count")
        if raw in (None, ""):
            school["student_count"] = None
        else:
            try:
                count = int(raw)
            except (TypeError, ValueError) as exc:
                raise ValueError("Número de alunos inválido.") from exc
            if count < 0:
                raise ValueError("Número de alunos inválido.")
            school["student_count"] = count
    if "inove_institution_name" in payload:
        typed = str(payload.get("inove_institution_name") or "").strip()
        school["inove_institution_name"] = typed or None
    settings[SCHOOL_PROFILE_KEY] = school
    tenant.settings = settings
    flag_modified(tenant, "settings")
    db.session.commit()
    if org_payload:
        update_organization_profile(tenant_id, org_payload)
    return get_school_profile(tenant_id)


def disconnect_school(tenant_id) -> dict[str, Any]:
    """Tira o vínculo com o inove4us. Eventos, turmas e aulas ficam."""
    if not uses_school_screen(tenant_id):
        raise ValueError("Esta empresa não usa a ficha da escola.")
    tenant = db.session.get(Tenant, tenant_id)
    if tenant is None:
        raise ValueError("Tenant não encontrado.")
    sites = OperationalSite.query.filter_by(tenant_id=tenant_id, is_active=True).all()
    linked = [site for site in sites if (site.inove_instituicao_id or "").strip()]
    if not linked:
        return get_school_profile(tenant_id)
    settings = dict(tenant.settings or {})
    school = dict(settings.get(SCHOOL_PROFILE_KEY) or {})
    school["last_inove_instituicao_id"] = linked[0].inove_instituicao_id
    settings[SCHOOL_PROFILE_KEY] = school
    tenant.settings = settings
    flag_modified(tenant, "settings")
    for site in linked:
        site.inove_instituicao_id = None
    db.session.commit()
    return get_school_profile(tenant_id)


def _card(tenant: Tenant, org: dict[str, Any], school: dict[str, Any], gemba) -> dict[str, Any]:
    from app.core.tenant_framework_resolver import resolve_framework_for_tenant
    from app.models.capacity_models import Professional

    framework = resolve_framework_for_tenant(tenant.id)
    framework_name = None
    if framework is not None:
        row = framework if isinstance(framework, Framework) else db.session.get(Framework, framework.id)
        framework_name = row.name if row is not None else None
    rounds = AssessmentSubmission.query.filter_by(tenant_id=tenant.id, status="completed").count()
    latest = (
        AssessmentSubmission.query.filter_by(tenant_id=tenant.id, status="completed")
        .order_by(AssessmentSubmission.created_at.desc())
        .first()
    )
    moment = None
    if latest is not None and latest.created_at is not None:
        moment = f"{_MONTHS[latest.created_at.month - 1]} {latest.created_at.year}"
    teachers = Professional.query.filter_by(
        tenant_id=tenant.id, is_active=True, school_function="Professor"
    ).count()
    people = Professional.query.filter_by(tenant_id=tenant.id, is_active=True).count()
    return {
        "name": tenant.name,
        "network": school.get("network"),
        "stages": school.get("stages"),
        "document": org.get("document"),
        "address": org.get("address"),
        "student_count": school.get("student_count"),
        "employee_count": org.get("employee_count"),
        "team_count": people,
        "teacher_count": teachers,
        "framework_name": framework_name or (gemba or {}).get("site_label") or "Educação",
        "round": rounds or None,
        "round_label": moment,
    }


def _connection(sites: list[OperationalSite], school: dict[str, Any], points, lessons) -> dict[str, Any]:
    linked = [site for site in sites if (site.inove_instituicao_id or "").strip()]
    institution_id = linked[0].inove_instituicao_id if linked else None
    if not institution_id:
        return {
            "connected": False,
            "institution_id": None,
            "institution_name": None,
            "last_sync_at": None,
            "classes_received": 0,
            "lessons_received_30d": 0,
        }
    typed = str(school.get("inove_institution_name") or "").strip()
    discovered = _institution_name(institution_id)
    return {
        "connected": True,
        "institution_id": institution_id,
        "institution_name": typed or discovered or institution_id,
        "last_sync_at": last_sync_at(institution_id),
        "classes_received": len(points),
        "lessons_received_30d": len(lessons),
        "history_id": school.get("last_inove_instituicao_id"),
    }


def _remember_event_institution_name(tenant, settings, school, sites) -> None:
    """Se o evento trouxer o nome e o campo estiver vazio, guarda o que chegou."""
    if str(school.get("inove_institution_name") or "").strip():
        return
    linked = [site for site in sites if (site.inove_instituicao_id or "").strip()]
    if not linked:
        return
    discovered = _institution_name(linked[0].inove_instituicao_id)
    if not discovered:
        return
    school["inove_institution_name"] = discovered
    settings[SCHOOL_PROFILE_KEY] = school
    tenant.settings = settings
    flag_modified(tenant, "settings")
    db.session.commit()


def _institution_name(institution_id: str) -> str | None:
    rows = (
        InoveInboundEvent.query.filter_by(instituicao_id=institution_id)
        .order_by(InoveInboundEvent.received_at.desc())
        .limit(20)
        .all()
    )
    for row in rows:
        payload = row.payload or {}
        for key in ("instituicao_nome", "nome_instituicao", "escola_nome"):
            value = str(payload.get(key) or "").strip()
            if value:
                return value
    return None


def _events(institution_id: str | None) -> list[dict[str, Any]]:
    if not institution_id:
        return []
    rows = (
        InoveInboundEvent.query.filter(
            InoveInboundEvent.instituicao_id == institution_id,
            InoveInboundEvent.status.in_(["processado", "ignorado"]),
        )
        .order_by(InoveInboundEvent.received_at.desc())
        .limit(30)
        .all()
    )
    payload = []
    for row in rows:
        body = {key: value for key, value in (row.payload or {}).items() if key not in _PRIVATE_FIELDS}
        payload.append(
            {
                "id": str(row.id),
                "event_type": row.event_type,
                "status": row.status,
                "received_at": row.received_at.isoformat() if row.received_at else None,
                "class_name": body.get("turma_nome") or None,
                "shift": body.get("turno") or None,
            }
        )
    return payload


def _units(sites, points, lessons) -> list[dict[str, Any]]:
    by_site: dict[str, list] = {}
    for point in points:
        by_site.setdefault(str(point.operational_site_id), []).append(point)
    lessons_by_point: dict[str, list] = {}
    for lesson in lessons:
        lessons_by_point.setdefault(str(lesson.gemba_point_id), []).append(lesson)
    rows = []
    for site in sites:
        site_points = by_site.get(str(site.id), [])
        teachers = set()
        shifts = []
        for point in site_points:
            if point.turno:
                shifts.append(point.turno)
            for lesson in lessons_by_point.get(str(point.id), []):
                if lesson.teacher_name:
                    teachers.add(lesson.teacher_name.strip())
        rows.append(
            {
                "id": str(site.id),
                "name": site.name,
                "address": site.location,
                "classes": len(site_points),
                "teachers": len(teachers),
                "shifts": sorted(set(shifts)),
                "connected": bool((site.inove_instituicao_id or "").strip()),
            }
        )
    return rows


def _classes(points, lessons) -> list[dict[str, Any]]:
    grouped: dict[str, list] = {}
    for lesson in lessons:
        grouped.setdefault(str(lesson.gemba_point_id), []).append(lesson)
    rows = []
    for point in sorted(points, key=lambda item: item.name or ""):
        own = grouped.get(str(point.id), [])
        total = len(own)
        given = sum(1 for lesson in own if lesson.status == "realizado")
        active = sum(1 for lesson in own if lesson.active_method and lesson.status == "realizado")
        occurrences = sum(1 for lesson in own if (lesson.occurrence_type or "").strip())
        rows.append(
            {
                "id": str(point.id),
                "site_id": str(point.operational_site_id),
                "name": point.name,
                "shift": point.turno or "",
                "stage": _stage(point.name),
                "reference_teacher": _reference_teacher(own),
                "lessons_given_pct": round(given / total * 100) if total else None,
                "active_method_pct": round(active / given * 100) if given else None,
                "occurrences": occurrences,
                "status": "Atenção" if occurrences >= _ATTENTION_AT else "Ativa",
                "href": f"/operational/planning?siteId={point.operational_site_id}&point={point.id}",
            }
        )
    return rows


def _reference_teacher(lessons) -> str | None:
    names = [lesson.teacher_name.strip() for lesson in lessons if (lesson.teacher_name or "").strip()]
    if not names:
        return None
    ranking = Counter(names)
    best = max(ranking.values())
    return sorted(name for name, count in ranking.items() if count == best)[0]


def _stage(name: str | None) -> str:
    text = (name or "").lower()
    if "médio" in text or "medio" in text or re.search(r"\bem\b", text) or "série" in text or "serie" in text:
        return "Ensino Médio"
    if "fundamental" in text or "ano" in text:
        return "Ensino Fundamental"
    return ""


def _filters(points) -> dict[str, list[str]]:
    shifts = sorted({point.turno for point in points if point.turno})
    stages = sorted({_stage(point.name) for point in points if _stage(point.name)})
    return {"shifts": shifts, "stages": stages}
