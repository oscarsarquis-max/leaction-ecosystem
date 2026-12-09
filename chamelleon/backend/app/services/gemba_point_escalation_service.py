"""Abre um Kaizen quando o mesmo ponto de Gemba repete ocorrência dentro da janela."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

from app.database.models import db
from app.models.kaizen_models import (
    DEFAULT_ROOT_CAUSE_ANALYSIS,
    RESTRICTION_CATEGORY_LABELS,
    STAGE_ALERTA,
    STAGE_CONCLUIDO,
    GembaEvent,
    GembaPoint,
    KaizenTicket,
    Restriction,
)


class GembaEscalationOutcome:
    def __init__(self, ticket: KaizenTicket | None, created: bool):
        self.ticket = ticket
        self.created = created


class GembaPointEscalationService:
    def check_and_escalate(
        self,
        gemba_point_id: uuid.UUID,
        reference_date: date,
        *,
        restriction_id: uuid.UUID | None = None,
        recurrence: dict[str, Any] | None = None,
    ) -> GembaEscalationOutcome:
        point = db.session.get(GembaPoint, gemba_point_id)
        if point is None or not point.is_active:
            return GembaEscalationOutcome(None, False)

        threshold = int((recurrence or {}).get("threshold") or 2)
        window_days = int((recurrence or {}).get("window_days") or 7)

        open_ticket = (
            KaizenTicket.query.filter(
                KaizenTicket.gemba_point_id == point.id,
                KaizenTicket.workflow_stage != STAGE_CONCLUIDO,
            )
            .order_by(KaizenTicket.created_at.desc())
            .first()
        )
        if open_ticket is not None:
            self._link(restriction_id, open_ticket.id)
            return GembaEscalationOutcome(open_ticket, False)

        window_start = reference_date - timedelta(days=window_days)
        candidates = (
            Restriction.query.filter(
                Restriction.gemba_point_id == point.id,
                Restriction.escalated_ticket_id.is_(None),
                Restriction.occurrence_date >= window_start,
                Restriction.occurrence_date <= reference_date,
            )
            .order_by(Restriction.occurrence_date.asc(), Restriction.created_at.asc())
            .all()
        )
        if len(candidates) < threshold:
            return GembaEscalationOutcome(None, False)

        lines = [self._line(row) for row in candidates]
        ticket = KaizenTicket(
            tenant_id=point.tenant_id,
            origin_event_id=candidates[-1].origin_event_id,
            operational_site_id=point.operational_site_id,
            gemba_point_id=point.id,
            title=f"{point.name}: {len(candidates)} ocorrências em {window_days} dias"[:255],
            description="Ocorrências neste ciclo:\n" + "\n".join(lines),
            workflow_stage=STAGE_ALERTA,
            root_cause_analysis=dict(DEFAULT_ROOT_CAUSE_ANALYSIS),
            is_operator_retrained=False,
        )
        db.session.add(ticket)
        db.session.flush()
        for row in candidates:
            row.escalated_ticket_id = ticket.id
        db.session.flush()
        return GembaEscalationOutcome(ticket, True)

    @staticmethod
    def _link(restriction_id: uuid.UUID | None, ticket_id: uuid.UUID) -> None:
        if restriction_id is None:
            return
        row = db.session.get(Restriction, restriction_id)
        if row is not None and row.escalated_ticket_id is None:
            row.escalated_ticket_id = ticket_id
            db.session.flush()

    @staticmethod
    def _line(row: Restriction) -> str:
        payload: dict[str, Any] = {}
        if row.origin_event_id:
            event = db.session.get(GembaEvent, row.origin_event_id)
            if event and isinstance(event.raw_payload, dict):
                payload = event.raw_payload
        parts = [
            row.occurrence_date.isoformat(),
            RESTRICTION_CATEGORY_LABELS.get(row.category, row.category),
        ]
        disciplina = str(payload.get("disciplina_nome") or "").strip()
        professor = str(payload.get("professor_nome") or "").strip()
        if disciplina:
            parts.append(disciplina)
        if professor:
            parts.append(professor)
        return "- " + " · ".join(parts)
