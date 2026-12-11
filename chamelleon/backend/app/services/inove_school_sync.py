"""Turmas, aulas da semana e KRs lidos do inove4us. A origem continua só de SELECT."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.database.models import db
from app.models.inove_sync_models import GembaLesson, GembaWeeklyLesson, InoveSyncedLesson
from app.models.kaizen_models import STAGE_CONCLUIDO, GembaPoint, KaizenTicket
from app.models.okr_models import OkrCheckin, OkrKeyResult
from app.models.operational_models import OperationalSite
from app.services.gemba_point_service import ensure_gemba_point, normalize_point_key

METRIC_METODOLOGIA = "aulas_metodologia_ativa_pct"
METRIC_SEM_INTERRUPCAO = "aulas_sem_interrupcao_pct"
METRIC_OCORRENCIAS = "ocorrencias_resolvidas_15d_pct"

SUGGESTED_METRIC_BY_TEXT = {
    "Aulas com metodologia ativa ou recurso digital registradas no inove4us": METRIC_METODOLOGIA,
    "Aulas sem interrupção por falha de equipamento ou internet": METRIC_SEM_INTERRUPCAO,
    "Ocorrências da sala de aula resolvidas em até 15 dias": METRIC_OCORRENCIAS,
}
AUTOMATIC_SOURCES = frozenset({"inove4us", "kaizen"})
_TURMA_PREFIX = "inove-turma:"


def week_start(value: date) -> date:
    return value - timedelta(days=value.weekday())


def as_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def turma_key(turma_id: int) -> str:
    return f"{_TURMA_PREFIX}{int(turma_id)}"


def aggregate_weekly(rows: list[dict[str, Any]]) -> dict[tuple[int, date], dict[str, int]]:
    """Soma planejadas, dadas, metodologia e ocorrências. Não guarda texto de aula."""
    buckets: dict[tuple[int, date], dict[str, int]] = {}

    def bucket(turma_id: int, day: date) -> dict[str, int]:
        key = (turma_id, week_start(day))
        if key not in buckets:
            buckets[key] = {
                "planned": 0,
                "given": 0,
                "with_active_method": 0,
                "interrupted": 0,
                "substitutions": 0,
            }
        return buckets[key]

    for row in rows:
        turma_id = row.get("turma_id")
        if turma_id is None:
            continue
        turma_id = int(turma_id)
        status = str(row.get("status") or "").strip().lower()
        planned_day = as_date(row.get("data_planejada"))
        done_day = as_date(row.get("data_conclusao")) or planned_day
        if status and status != "draft" and planned_day is not None:
            bucket(turma_id, planned_day)["planned"] += 1
        if status == "realizado" and done_day is not None:
            given = bucket(turma_id, done_day)
            given["given"] += 1
            if str(row.get("dinamica_ativa_id") or "").strip():
                given["with_active_method"] += 1
        tipo = str(row.get("ocorrencia_tipo") or "").strip().lower()
        event_day = as_date(row.get("data_evento")) or planned_day
        if tipo in {"interrompida", "substituicao"} and event_day is not None:
            target = bucket(turma_id, event_day)
            if tipo == "interrompida":
                target["interrupted"] += 1
            else:
                target["substitutions"] += 1
    return buckets


def linked_sites() -> list[OperationalSite]:
    return (
        OperationalSite.query.filter(
            OperationalSite.is_active.is_(True),
            OperationalSite.inove_instituicao_id.isnot(None),
            OperationalSite.inove_instituicao_id != "",
        )
        .order_by(OperationalSite.created_at.asc())
        .all()
    )


def school_is_linked(tenant_id: uuid.UUID) -> bool:
    return (
        OperationalSite.query.filter(
            OperationalSite.tenant_id == tenant_id,
            OperationalSite.is_active.is_(True),
            OperationalSite.inove_instituicao_id.isnot(None),
            OperationalSite.inove_instituicao_id != "",
        ).first()
        is not None
    )


def apply_turmas(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Cria ou atualiza o ponto da turma. Desativada fica inativa; o histórico permanece."""
    created = 0
    updated = 0
    deactivated = 0
    for row in rows:
        site = _site_for(str(row.get("instituicao_b2b_id") or ""))
        if site is None or row.get("turma_id") is None:
            continue
        point, was_created = _upsert_turma(site, row)
        if point is None:
            continue
        if was_created:
            created += 1
        else:
            updated += 1
        if not point.is_active:
            deactivated += 1
    return {"turmas_created": created, "turmas_updated": updated, "turmas_deactivated": deactivated}


def apply_weekly(rows: list[dict[str, Any]], turma_rows: list[dict[str, Any]]) -> dict[str, int]:
    points = _points_for_turmas(turma_rows)
    buckets = aggregate_weekly(rows)
    now = datetime.now(timezone.utc)
    written = 0
    for point in points.values():
        GembaWeeklyLesson.query.filter_by(gemba_point_id=point.id).delete(synchronize_session=False)
    for (turma_id, start), counts in buckets.items():
        point = points.get(turma_id)
        if point is None:
            continue
        db.session.add(
            GembaWeeklyLesson(
                tenant_id=point.tenant_id,
                gemba_point_id=point.id,
                week_start=start,
                planned=counts["planned"],
                given=counts["given"],
                with_active_method=counts["with_active_method"],
                interrupted=counts["interrupted"],
                substitutions=counts["substitutions"],
                synced_at=now,
            )
        )
        written += 1
    return {"weeks": written}


_LESSON_STATUSES = frozenset({"planejado", "em_execucao", "realizado"})


def rebuild_gemba_lessons_if_empty() -> int:
    """Primeira subida com a tabela nova: relê os eventos que já estavam guardados."""
    from app.models.inove_inbound_models import InoveInboundEvent
    from app.services.inove_inbound_service import process_institution

    if GembaLesson.query.first() is not None:
        return 0
    ids = [
        row[0]
        for row in db.session.query(InoveInboundEvent.instituicao_id)
        .filter(InoveInboundEvent.status.in_(("pendente", "processado")))
        .distinct()
        .all()
        if row[0] and row[0] != "-"
    ]
    rebuilt = 0
    for instituicao_id in ids:
        try:
            process_institution(instituicao_id)
            rebuilt += 1
        except Exception:
            db.session.rollback()
    return rebuilt


def apply_lessons(rows: list[dict[str, Any]], turma_rows: list[dict[str, Any]]) -> dict[str, int]:
    """Grava uma linha por aula. Evento sem um campo não apaga o que já estava."""
    points = _points_for_turmas(turma_rows)
    now = datetime.now(timezone.utc)
    seen: set[tuple[uuid.UUID, str]] = set()
    written = 0
    for row in rows:
        turma_id = row.get("turma_id")
        external = str(row.get("external_lesson_id") or "").strip()[:64]
        day = as_date(row.get("data_planejada") or row.get("data_evento"))
        if turma_id is None or not external or day is None:
            continue
        point = points.get(int(turma_id))
        if point is None:
            continue
        status = str(row.get("status") or "").strip().lower()
        if status not in _LESSON_STATUSES:
            status = "planejado"
        method_name = str(row.get("metodologia_nome") or row.get("dinamica_ativa_id") or "").strip()
        active = bool(str(row.get("dinamica_ativa_id") or "").strip())
        occurrence = str(row.get("ocorrencia_tipo") or "").strip()
        discipline = str(row.get("disciplina_nome") or "").strip()
        teacher = str(row.get("professor_nome") or "").strip()
        existing = GembaLesson.query.filter_by(
            tenant_id=point.tenant_id,
            external_lesson_id=external,
        ).first()
        if existing is None:
            existing = GembaLesson(
                tenant_id=point.tenant_id,
                gemba_point_id=point.id,
                external_lesson_id=external,
                lesson_date=day,
                status=status,
                active_method=active,
            )
            db.session.add(existing)
        existing.gemba_point_id = point.id
        existing.lesson_date = day
        if status:
            existing.status = status
        if discipline:
            existing.discipline_name = discipline[:160]
        if teacher:
            existing.teacher_name = teacher[:160]
        if method_name:
            existing.method_name = method_name[:160]
        if active:
            existing.active_method = True
        if occurrence:
            existing.occurrence_type = occurrence[:40]
        existing.updated_at = now
        seen.add((point.tenant_id, external))
        written += 1
    point_ids = {point.id for point in points.values()}
    if point_ids:
        for lesson in GembaLesson.query.filter(GembaLesson.gemba_point_id.in_(point_ids)).all():
            if (lesson.tenant_id, lesson.external_lesson_id) not in seen:
                db.session.delete(lesson)
    return {"lessons": written}


def bind_metric_keys(tenant_id: uuid.UUID) -> int:
    """Liga o KR automático só quando o texto ainda é o da sugestão e a fonte não foi desligada."""
    bound = 0
    rows = OkrKeyResult.query.filter_by(tenant_id=tenant_id).all()
    for kr in rows:
        if kr.metric_key:
            continue
        if (kr.measurement_source or "") not in AUTOMATIC_SOURCES:
            continue
        key = SUGGESTED_METRIC_BY_TEXT.get((kr.description or "").strip())
        if not key:
            continue
        kr.metric_key = key
        bound += 1
    return bound


def apply_metric_checkins(tenant_id: uuid.UUID) -> dict[str, float | None]:
    values = metric_values(tenant_id)
    updated = 0
    for kr in OkrKeyResult.query.filter_by(tenant_id=tenant_id).all():
        if not kr.metric_key or kr.metric_key not in values:
            continue
        value = values[kr.metric_key]
        if value is None:
            continue
        last = (
            OkrCheckin.query.filter_by(kind="kr", ref_id=kr.id)
            .order_by(OkrCheckin.recorded_at.desc())
            .first()
        )
        if last is not None and abs(float(last.value) - value) < 0.05:
            kr.current_value = value
            continue
        kr.current_value = value
        db.session.add(
            OkrCheckin(
                tenant_id=tenant_id,
                kind="kr",
                ref_id=kr.id,
                value=value,
                source="inove-sync",
            )
        )
        updated += 1
    values["checkins"] = updated
    return values


def metric_values(tenant_id: uuid.UUID) -> dict[str, float | None]:
    rows = GembaWeeklyLesson.query.filter_by(tenant_id=tenant_id).all()
    given = sum(int(row.given or 0) for row in rows)
    method = sum(int(row.with_active_method or 0) for row in rows)
    interrupted = sum(int(row.interrupted or 0) for row in rows)
    values: dict[str, float | None] = {
        METRIC_METODOLOGIA: None,
        METRIC_SEM_INTERRUPCAO: None,
        METRIC_OCORRENCIAS: None,
    }
    if given:
        values[METRIC_METODOLOGIA] = round(100.0 * method / given, 1)
        values[METRIC_SEM_INTERRUPCAO] = round(max(0.0, 100.0 * (1.0 - interrupted / given)), 1)
    opened, resolved = _occurrence_resolution(tenant_id)
    if opened:
        values[METRIC_OCORRENCIAS] = round(100.0 * resolved / opened, 1)
    return values


def refresh_school_metrics(tenant_ids: set[uuid.UUID]) -> int:
    checkins = 0
    for tenant_id in tenant_ids:
        bind_metric_keys(tenant_id)
        result = apply_metric_checkins(tenant_id)
        checkins += int(result.get("checkins") or 0)
    return checkins


def _occurrence_resolution(tenant_id: uuid.UUID) -> tuple[int, int]:
    event_ids = {
        row.gemba_event_id
        for row in InoveSyncedLesson.query.filter_by(status="ingested").all()
        if row.gemba_event_id is not None
    }
    if not event_ids:
        return 0, 0
    tickets = KaizenTicket.query.filter(
        KaizenTicket.tenant_id == tenant_id,
        KaizenTicket.origin_event_id.in_(event_ids),
    ).all()
    opened = len(tickets)
    resolved = 0
    for ticket in tickets:
        if ticket.workflow_stage != STAGE_CONCLUIDO:
            continue
        if ticket.created_at is None or ticket.updated_at is None:
            continue
        if ticket.updated_at - ticket.created_at <= timedelta(days=15):
            resolved += 1
    return opened, resolved


def _site_for(instituicao_key: str) -> OperationalSite | None:
    if not instituicao_key:
        return None
    return (
        OperationalSite.query.filter_by(inove_instituicao_id=instituicao_key, is_active=True)
        .order_by(OperationalSite.created_at.asc())
        .first()
    )


def _upsert_turma(site: OperationalSite, row: dict[str, Any]) -> tuple[GembaPoint | None, bool]:
    nome = str(row.get("turma_nome") or row.get("nome") or "").strip()
    turno = str(row.get("turno") or "").strip()[:40] or None
    ativo = bool(row.get("ativo", True))
    key = turma_key(int(row["turma_id"]))
    point = GembaPoint.query.filter_by(
        operational_site_id=site.id,
        kind="turma",
        external_key=key,
    ).first()
    created = False
    if point is None and nome:
        legacy = GembaPoint.query.filter_by(
            operational_site_id=site.id,
            kind="turma",
            external_key=normalize_point_key(nome),
        ).first()
        if legacy is not None and not str(legacy.external_key).startswith(_TURMA_PREFIX):
            legacy.external_key = key
            point = legacy
    if point is None:
        if not ativo or not nome:
            return None, False
        point, created = ensure_gemba_point(
            tenant_id=site.tenant_id,
            operational_site_id=site.id,
            kind="turma",
            name=nome,
            external_key=key,
        )
    if nome:
        point.name = nome[:255]
    point.turno = turno
    point.is_active = ativo
    return point, created


def _points_for_turmas(rows: list[dict[str, Any]]) -> dict[int, GembaPoint]:
    found: dict[int, GembaPoint] = {}
    for row in rows:
        if row.get("turma_id") is None:
            continue
        site = _site_for(str(row.get("instituicao_b2b_id") or ""))
        if site is None:
            continue
        point = GembaPoint.query.filter_by(
            operational_site_id=site.id,
            kind="turma",
            external_key=turma_key(int(row["turma_id"])),
        ).first()
        if point is not None:
            found[int(row["turma_id"])] = point
    return found
