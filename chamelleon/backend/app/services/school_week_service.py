"""Semana da escola: aulas do dia e compromissos da unidade.

A tela existe quando o perfil de gemba pede `semana_escola`. Construção não passa por aqui.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.database.models import db
from app.models.inove_sync_models import GembaLesson
from app.models.kaizen_models import GembaPoint
from app.models.okr_models import OkrKeyResult
from app.models.operational_models import NON_COMPLETION_CAUSES, OperationalSite, WeeklyCommitment
from app.services.field_operations_profile_service import gemba_for_site, gemba_for_tenant
from app.services.inove_inbound_service import last_sync_at
from app.services.inove_school_sync import METRIC_METODOLOGIA, week_start

_WEEKDAYS = ("Seg", "Ter", "Qua", "Qui", "Sex")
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
_CELL = {
    "todas_dadas": {"bg": "#dcfce7", "bd": "#86efac", "fg": "#14532d", "legend": "todas dadas"},
    "substituicao": {"bg": "#fef3c7", "bd": "#fcd34d", "fg": "#78350f", "legend": "com substituição"},
    "interrompida": {"bg": "#fee2e2", "bd": "#fca5a5", "fg": "#7f1d1d", "legend": "interrompida"},
    "planejada": {"bg": "#f8faf7", "bd": "#e2e7e1", "fg": "#5d6b63", "legend": "planejada"},
    "sem_aula": {"bg": "#f1f3f0", "bd": "#f1f3f0", "fg": "#94a3b8", "legend": "sem aula"},
}
_CAUSE_BY_OCCURRENCE = {
    "substituicao": "Falta de substituto",
    "substituição": "Falta de substituto",
    "falta de substituto": "Falta de substituto",
    "equipamento": "Equipamento",
    "internet": "Internet",
    "reunião extra": "Reunião extra",
    "reuniao extra": "Reunião extra",
    "evento da escola": "Evento da escola",
    "outro": "Outro",
    "interrompida": "Aula interrompida",
}


def parse_iso_week(value: str | None, today: date) -> date:
    text = str(value or "").strip()
    if not text:
        return week_start(today)
    try:
        year_text, week_text = text.split("-W", 1)
        return date.fromisocalendar(int(year_text), int(week_text), 1)
    except (TypeError, ValueError):
        raise ValueError("Semana inválida. Use YYYY-Www.") from None


def build_school_week(
    tenant_id: uuid.UUID,
    *,
    week: str | None = None,
    site_id: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    today = today or date.today()
    monday = parse_iso_week(week, today)
    friday = monday + timedelta(days=4)
    days = [monday + timedelta(days=offset) for offset in range(5)]
    site = _site(tenant_id, site_id)
    profile = gemba_for_tenant(tenant_id)
    if profile is None and site is not None:
        profile = gemba_for_site(site)
    if profile is None or profile.get("planning_view") != "semana_escola":
        return {
            "planning_view": (profile or {}).get("planning_view"),
            "menu_label": (profile or {}).get("planning_menu_label"),
        }
    connected = bool(site and str(site.inove_instituicao_id or "").strip())
    synced = last_sync_at(site.inove_instituicao_id) if connected else None
    point_ids = _point_ids(site.id) if connected else []
    lessons = _lessons(tenant_id, point_ids, monday, friday) if connected else []
    commitments = _commitments(tenant_id, site.id, monday - timedelta(weeks=7), friday)
    week_commitments = [row for row in commitments if monday <= row.commitment_date <= friday]
    return {
        "planning_view": "semana_escola",
        "menu_label": profile["planning_menu_label"],
        "site_id": str(site.id),
        "site_name": site.name,
        "week": f"{monday.isocalendar().year}-W{monday.isocalendar().week:02d}",
        "week_label": _range_label(monday, friday),
        "today": today.isoformat(),
        "connected": connected,
        "sync_label": _sync_label(synced, connected),
        "last_sync_at": synced,
        "connect_href": "/operational/sites",
        "days": [_day_header(day, today) for day in days],
        "legend": [
            {"key": key, "label": spec["legend"], "bg": spec["bg"], "bd": spec["bd"]}
            for key, spec in _CELL.items()
        ],
        "indicators": _indicators(
            lessons, commitments, days, today, tenant_id, point_ids
        ),
        "grid": _grid(lessons, days, today),
        "commitments": [_commitment_view(row, today) for row in week_commitments],
        "series": _series(commitments, monday, today),
        "causes": _causes(tenant_id, point_ids, commitments, monday),
        "causes_list": list(NON_COMPLETION_CAUSES),
        "empty_lessons": connected and not lessons,
        "empty_commitments": not week_commitments,
    }


def challenge_from_cause(tenant_id: uuid.UUID, cause: str) -> dict[str, Any]:
    from flask import g

    from app.models.okr_models import OkrKeyResult
    from app.models.td_models import TdKanbanStage, TdOriginType, TdSprint
    from app.services.sector_glossary import glossary_for_tenant
    from app.services.td_gemba_facts import _canteiro_title, _turma_title
    from app.services.td_service import TdService

    label = str(cause or "").strip()
    if label not in NON_COMPLETION_CAUSES:
        raise ValueError("Escolha uma causa da lista.")
    glossary = glossary_for_tenant(tenant_id)
    metric_key = _metric_key_for_cause(label, glossary)
    kr = None
    if metric_key:
        kr = (
            OkrKeyResult.query.filter_by(tenant_id=tenant_id, metric_key=metric_key)
            .order_by(OkrKeyResult.created_at.asc())
            .first()
        )
    block_id = kr.framework_block_id if kr is not None and kr.framework_block_id else None
    domain = (kr.domain_key if kr is not None and kr.domain_key else "") or "gemba"
    titles = glossary.get("investigation_titles") or {}
    kind = _kind_for_cause(label, glossary) or ("impeditivo" if "impeditivo" in titles else "interrupcao")
    title = _canteiro_title(label, glossary) if "impeditivo" in titles and "interrupcao" not in titles else _turma_title(label, kind, glossary)
    total, period_days = _cause_count(tenant_id, label)
    from app.services.manager_language import occurrence_sentence

    description = occurrence_sentence(label, total, period_days)
    g.tenant_id = tenant_id
    plan = TdService()._resolve_plan_for_write(None)
    sprint = TdSprint(
        tenant_id=tenant_id,
        plan_id=plan.id,
        title=title,
        description=description,
        paneldx_domain=domain,
        origin_type=TdOriginType.KAIZEN_EMERGENT.value,
        kanban_stage=TdKanbanStage.KAIZEN_ENTRADA.value,
        framework_block_id=block_id,
        linked_kr_id=kr.id if kr is not None else None,
        current_state_gap=description,
        goals_payload={"cause": label, "count": total},
    )
    db.session.add(sprint)
    db.session.commit()
    return {"status": "ok", "sprint": sprint.to_dict()}


def _kind_for_cause(cause: str, glossary: dict[str, Any]) -> str | None:
    from app.services.sector_glossary import fold

    folded = fold(cause)
    metrics = glossary.get("gemba_metrics") or {}
    found = None
    found_len = 0
    for kind in metrics:
        stem = fold(str(kind))[:6]
        if stem and stem in folded and len(stem) > found_len:
            found = str(kind)
            found_len = len(stem)
    return found


def _metric_key_for_cause(cause: str, glossary: dict[str, Any]) -> str | None:
    kind = _kind_for_cause(cause, glossary)
    if not kind:
        return None
    metric = (glossary.get("gemba_metrics") or {}).get(kind)
    return str(metric) if metric else None


def _cause_count(tenant_id: uuid.UUID, label: str) -> tuple[int, int]:
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    start = monday - timedelta(weeks=3)
    end = monday + timedelta(days=4)
    period_days = max(1, (end - start).days)
    site = _site(tenant_id, None)
    if site is None:
        return 0, period_days
    points = _point_ids(site.id)
    commitments = _commitments(tenant_id, site.id, start, end)
    total = next((item["count"] for item in _causes(tenant_id, points, commitments, monday) if item["label"] == label), 0)
    return total, period_days


def _site(tenant_id: uuid.UUID, site_id: str | None) -> OperationalSite | None:
    query = OperationalSite.query.filter_by(tenant_id=tenant_id, is_active=True)
    if site_id:
        try:
            wanted = uuid.UUID(str(site_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("Unidade inválida.") from exc
        return query.filter_by(id=wanted).first()
    sites = query.order_by(OperationalSite.created_at.asc()).all()
    for site in sites:
        if str(site.inove_instituicao_id or "").strip():
            return site
    return sites[0] if sites else None


def _point_ids(site_id: uuid.UUID) -> list[uuid.UUID]:
    return [
        row.id
        for row in GembaPoint.query.filter_by(operational_site_id=site_id, kind="turma").all()
    ]


def _lessons(
    tenant_id: uuid.UUID, point_ids: list[uuid.UUID], start: date, end: date
) -> list[GembaLesson]:
    if not point_ids:
        return []
    return (
        GembaLesson.query.filter(
            GembaLesson.tenant_id == tenant_id,
            GembaLesson.gemba_point_id.in_(point_ids),
            GembaLesson.lesson_date >= start,
            GembaLesson.lesson_date <= end,
        )
        .order_by(GembaLesson.lesson_date.asc(), GembaLesson.discipline_name.asc())
        .all()
    )


def _commitments(
    tenant_id: uuid.UUID, site_id: uuid.UUID, start: date, end: date
) -> list[WeeklyCommitment]:
    return (
        WeeklyCommitment.query.filter(
            WeeklyCommitment.tenant_id == tenant_id,
            WeeklyCommitment.operational_site_id == site_id,
            WeeklyCommitment.commitment_date >= start,
            WeeklyCommitment.commitment_date <= end,
        )
        .order_by(WeeklyCommitment.commitment_date.asc(), WeeklyCommitment.sequence.asc())
        .all()
    )


def _indicators(
    lessons, commitments, days, today: date, tenant_id: uuid.UUID, point_ids: list[uuid.UUID]
) -> dict[str, Any]:
    cutoff = min(today, days[-1])
    in_week = [row for row in lessons if row.lesson_date <= cutoff]
    planned = len(in_week)
    given_rows = [row for row in in_week if row.status == "realizado"]
    given = len(given_rows)
    previous_start = days[0] - timedelta(days=7)
    previous_end = previous_start + timedelta(days=4)
    previous = _lessons(tenant_id, point_ids, previous_start, previous_end)
    previous_planned = len(previous)
    previous_given = sum(1 for row in previous if row.status == "realizado")
    active = sum(1 for row in given_rows if row.active_method)
    interrupted = [row for row in in_week if _is_interrupted(row)]
    due = [row for row in commitments if days[0] <= row.commitment_date < today]
    due = [row for row in due if row.commitment_date <= days[-1]]
    done = sum(1 for row in due if row.is_completed is True)
    still = sum(1 for row in commitments if today <= row.commitment_date <= days[-1])
    kr = (
        OkrKeyResult.query.filter_by(tenant_id=tenant_id, metric_key=METRIC_METODOLOGIA)
        .order_by(OkrKeyResult.created_at.asc())
        .first()
    )
    previous_active = [
        row for row in previous if row.status == "realizado" and row.active_method
    ]
    previous_given_rows = [row for row in previous if row.status == "realizado"]
    return {
        "given": {
            "label": "Aulas dadas até hoje",
            "pct": _pct(given, planned),
            "given": given,
            "planned": planned,
            "previous_pct": _pct(previous_given, previous_planned),
            "hint": _given_hint(given, planned, _pct(previous_given, previous_planned)),
        },
        "active_method": {
            "label": "Com metodologia ativa",
            "pct": _pct(active, given),
            "kr_label": "LA-2" if kr is not None else None,
            "target": kr.target_value if kr is not None else None,
            "delta": _delta(
                _pct(active, given),
                _pct(len(previous_active), len(previous_given_rows)),
            ),
            "hint": _method_hint(
                _pct(active, given),
                kr.target_value if kr is not None else None,
                kr is not None,
                _delta(
                    _pct(active, given),
                    _pct(len(previous_active), len(previous_given_rows)),
                ),
            ),
        },
        "interrupted": {
            "label": "Aulas interrompidas",
            "count": len(interrupted),
            "hint": _interrupted_hint(interrupted),
        },
        "commitments": {
            "label": "Compromissos cumpridos",
            "done": done,
            "due": len(due),
            "still": still,
            "hint": _commitment_hint(done, len(due), still),
        },
    }


def _grid(lessons: list[GembaLesson], days: list[date], today: date) -> list[dict[str, Any]]:
    points = {
        point.id: point
        for point in GembaPoint.query.filter(
            GembaPoint.id.in_({row.gemba_point_id for row in lessons} or {uuid.uuid4()})
        ).all()
    }
    grouped: dict[uuid.UUID, list[GembaLesson]] = {}
    for row in lessons:
        grouped.setdefault(row.gemba_point_id, []).append(row)
    grid = []
    for point_id, rows in grouped.items():
        point = points.get(point_id)
        cells = []
        given_until = 0
        planned_until = 0
        active = 0
        given_for_method = 0
        for day in days:
            day_rows = [row for row in rows if row.lesson_date == day]
            state, text = _day_state(day_rows, day, today)
            spec = _CELL[state]
            cells.append(
                {
                    "date": day.isoformat(),
                    "state": state,
                    "text": text,
                    "bg": spec["bg"],
                    "bd": spec["bd"],
                    "fg": spec["fg"],
                }
            )
            if day <= today:
                planned_until += len(day_rows)
                given_until += sum(1 for row in day_rows if row.status == "realizado")
                for row in day_rows:
                    if row.status == "realizado":
                        given_for_method += 1
                        if row.active_method:
                            active += 1
        teachers = [row.teacher_name for row in rows if row.teacher_name]
        interrupted = sum(1 for row in rows if _is_interrupted(row) and row.lesson_date <= today)
        grid.append(
            {
                "point_id": str(point_id),
                "name": point.name if point else "Turma",
                "shift": point.turno if point else None,
                "done": f"{given_until}/{planned_until}",
                "done_short": given_until < planned_until,
                "active": f"{_pct(active, given_for_method)}%" if given_for_method else "—",
                "cells": cells,
                "lessons": [_lesson_view(row) for row in sorted(rows, key=lambda item: (item.lesson_date, item.discipline_name or ""))],
                "interruptions": interrupted,
                "reference_teacher": _mode(teachers),
            }
        )
    grid.sort(key=lambda item: item["name"])
    return grid


def _day_state(rows: list[GembaLesson], day: date, today: date) -> tuple[str, str]:
    if not rows:
        return "sem_aula", "—"
    if day > today:
        return "planejada", f"{len(rows)} plan."
    given = sum(1 for row in rows if row.status == "realizado")
    if any(_is_interrupted(row) for row in rows):
        return "interrompida", f"{given}/{len(rows)}"
    if any(_is_substitution(row) for row in rows):
        return "substituicao", f"{given}/{len(rows)}"
    if given == 0:
        return "planejada", f"{len(rows)} plan."
    return "todas_dadas", f"{given}/{len(rows)}"


def _lesson_view(row: GembaLesson) -> dict[str, Any]:
    if _is_interrupted(row):
        status, bg, fg = "Interrompida", "#fee2e2", "#991b1b"
        note = f"Interrompida: {_cause_of_lesson(row) or 'sem causa informada'}"
    elif _is_substitution(row):
        status, bg, fg = "Substituição", "#fef3c7", "#92400e"
        note = row.method_name or "Substituição registrada no inove4us"
    elif row.status == "realizado":
        status, bg, fg = "Dada", "#dcfce7", "#166534"
        note = row.method_name or "Aula registrada no inove4us"
    elif row.status == "em_execucao":
        status, bg, fg = "Em aula", "#f1f5f9", "#334155"
        note = row.method_name or "Em andamento no inove4us"
    else:
        status, bg, fg = "Planejada", "#f1f5f9", "#334155"
        note = "Planejada no inove4us"
    return {
        "id": str(row.id),
        "day": _WEEKDAYS[row.lesson_date.weekday()],
        "date": row.lesson_date.isoformat(),
        "subject": row.discipline_name or "Aula",
        "teacher": row.teacher_name or "sem professor",
        "note": note,
        "status": status,
        "bg": bg,
        "fg": fg,
    }


def _commitment_view(row: WeeklyCommitment, today: date) -> dict[str, Any]:
    if row.is_completed is True:
        status, bg, fg = "Feito", "#dcfce7", "#166534"
        why = ""
    elif row.is_completed is False:
        status, bg, fg = "Não feito", "#fee2e2", "#991b1b"
        why = f"Causa: {row.non_completion_cause}"
        if row.non_completion_note:
            why = f"{why}. {row.non_completion_note}"
    elif row.commitment_date < today:
        status, bg, fg = "Atrasado", "#fef3c7", "#92400e"
        why = ""
    else:
        status, bg, fg = "Pendente", "#f1f5f9", "#334155"
        why = "Vence hoje" if row.commitment_date == today else ""
    name = row.responsible_name or "Sem responsável"
    return {
        "id": str(row.id),
        "description": row.description,
        "responsible_name": name,
        "initials": _initials(name) if row.responsible_name else "—",
        "day": _WEEKDAYS[row.commitment_date.weekday()] if row.commitment_date.weekday() < 5 else row.commitment_date.strftime("%d/%m"),
        "date": row.commitment_date.isoformat(),
        "status": status,
        "why": why,
        "bg": bg,
        "fg": fg,
        "is_completed": row.is_completed,
        "non_completion_cause": row.non_completion_cause,
    }


def _series(rows: list[WeeklyCommitment], monday: date, today: date) -> dict[str, Any]:
    bars = []
    current = None
    for offset in range(7, -1, -1):
        start = monday - timedelta(weeks=offset)
        end = start + timedelta(days=4)
        due_limit = today if start == monday else end + timedelta(days=1)
        due = [row for row in rows if start <= row.commitment_date <= end and row.commitment_date < due_limit]
        done = sum(1 for row in due if row.is_completed is True)
        pct = _pct(done, len(due))
        week_no = start.isocalendar().week
        bars.append(
            {
                "label": f"S{week_no}",
                "pct": pct,
                "tip": f"Semana {week_no}: {pct}%" if pct is not None else f"Semana {week_no}: sem vencidos",
                "current": start == monday,
            }
        )
        if start == monday:
            current = pct
    return {"current_pct": current, "bars": bars}


def _causes(
    tenant_id: uuid.UUID,
    point_ids: list[uuid.UUID],
    commitments: list[WeeklyCommitment],
    monday: date,
) -> list[dict[str, Any]]:
    start = monday - timedelta(weeks=3)
    end = monday + timedelta(days=4)
    counts = {cause: 0 for cause in NON_COMPLETION_CAUSES}
    older = _lessons(tenant_id, point_ids, start, end)
    for row in older:
        cause = _cause_of_lesson(row)
        if cause:
            counts[cause] = counts.get(cause, 0) + 1
    for row in commitments:
        if row.is_completed is False and start <= row.commitment_date <= end and row.non_completion_cause:
            counts[row.non_completion_cause] = counts.get(row.non_completion_cause, 0) + 1
    ranked = sorted(((label, total) for label, total in counts.items() if total), key=lambda item: (-item[1], item[0]))
    top = ranked[0][1] if ranked else 1
    return [
        {"label": label, "count": total, "width": round(100 * total / top)}
        for label, total in ranked
    ]


def _is_interrupted(row: GembaLesson) -> bool:
    return str(row.occurrence_type or "").strip().lower() == "interrompida"


def _is_substitution(row: GembaLesson) -> bool:
    return str(row.occurrence_type or "").strip().lower() in {"substituicao", "substituição"}


def _cause_of_lesson(row: GembaLesson) -> str | None:
    text = str(row.occurrence_type or "").strip().lower()
    if not text or text in {"planejado"}:
        return None
    if text in _CAUSE_BY_OCCURRENCE:
        return _CAUSE_BY_OCCURRENCE[text]
    if "equip" in text:
        return "Equipamento"
    if "internet" in text or "rede" in text:
        return "Internet"
    if "substit" in text:
        return "Falta de substituto"
    if text:
        return "Outro"
    return None


def _pct(part: int, whole: int) -> int | None:
    if not whole:
        return None
    return round(100 * part / whole)


def _delta(current: int | None, previous: int | None) -> int | None:
    if current is None or previous is None:
        return None
    return current - previous


def _given_hint(given: int, planned: int, previous: int | None) -> str:
    base = f"{given} de {planned} aulas planejadas" if planned else "Nenhuma aula planejada até hoje"
    if previous is None:
        return base
    return f"{base} · semana passada {previous}%"


def _method_hint(pct: int | None, target: float | None, has_kr: bool, delta: int | None) -> str:
    parts = ["Das aulas dadas"]
    if has_kr:
        meta = f"{round(target)}%" if target is not None else "—"
        parts.append(f"KR LA-2 (meta {meta})")
    if delta is not None:
        sign = "+" if delta > 0 else ""
        parts.append(f"{sign}{delta} pts na semana")
    if pct is None:
        parts = ["Ainda não há aula dada nesta semana"]
    return " · ".join(parts)


def _interrupted_hint(rows: list[GembaLesson]) -> str:
    if not rows:
        return "Nenhuma nesta semana"
    names = []
    for row in rows:
        point = db.session.get(GembaPoint, row.gemba_point_id)
        names.append(point.name if point else "turma")
    unique = list(dict.fromkeys(names))
    causes = list(dict.fromkeys(_cause_of_lesson(row) or "Outro" for row in rows))
    if len(unique) == 1:
        where = f"Todas no {unique[0]}"
        if len(causes) == 1:
            return f"{where}, por {causes[0].lower()}"
        return where
    return f"Em {len(unique)} turmas"


def _commitment_hint(done: int, due: int, still: int) -> str:
    if not due:
        pending = f"{still} ainda nesta semana" if still else "Nenhum venceu ainda"
        return pending
    tail = f"{still} ainda nesta semana" if still else "nenhum restante na semana"
    return f"Dos que já venceram · {tail}"


def _sync_label(moment: str | None, connected: bool) -> str:
    if not connected:
        return "não conectado ao inove4us"
    if not moment:
        return "inove4us · ainda sem atualização"
    try:
        parsed = datetime.fromisoformat(moment)
    except ValueError:
        return "inove4us · sincronizado"
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    minutes = max(0, int((datetime.now(timezone.utc) - parsed).total_seconds() // 60))
    if minutes < 1:
        return "inove4us · sincronizado há instantes"
    if minutes < 60:
        return f"inove4us · sincronizado há {minutes} min"
    hours = minutes // 60
    if hours < 48:
        return f"inove4us · sincronizado há {hours} h"
    return f"inove4us · sincronizado há {hours // 24} dias"


def _day_header(day: date, today: date) -> dict[str, Any]:
    label = f"{_WEEKDAYS[day.weekday()]} {day.day}"
    return {
        "date": day.isoformat(),
        "label": f"{label} · hoje" if day == today else label,
        "is_today": day == today,
    }


def _range_label(start: date, end: date) -> str:
    if start.month == end.month:
        return f"{start.day} a {end.day} de {_MONTHS[start.month - 1]}"
    return (
        f"{start.day} de {_MONTHS[start.month - 1]} a "
        f"{end.day} de {_MONTHS[end.month - 1]}"
    )


def _initials(name: str) -> str:
    parts = [part for part in name.split() if part]
    if not parts:
        return "—"
    return "".join(part[0] for part in parts[:2]).upper()


def _mode(values: list[str]) -> str | None:
    if not values:
        return None
    return max(set(values), key=values.count)
