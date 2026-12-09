"""Ingestão de eventos operacionais Gemba a partir de micro-serviços satélites."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from app.database.models import Tenant, db
from app.models.kaizen_models import (
    DEFAULT_ROOT_CAUSE_ANALYSIS,
    EVENT_TYPE_AULA_INTERROMPIDA,
    EVENT_TYPE_AULA_SUBSTITUICAO,
    EVENT_TYPE_RDO_FINALIZED,
    SOURCE_APP_DIARIO_OBRA,
    SOURCE_APP_INOVE4US,
    STAGE_ALERTA,
    GembaEvent,
    GembaPoint,
    KaizenTicket,
    Restriction,
)
from app.models.operational_models import OperationalSite
from app.services.andon_triage_service import AndonTriageService
from app.services.field_operations_profile_service import resolve_gemba_profile
from app.services.gemba_point_escalation_service import GembaPointEscalationService
from app.services.operational_service import OperationalService
from app.services.restriction_escalation_service import RestrictionEscalationService


class GembaIngestionResult:
    def __init__(
        self,
        event: GembaEvent,
        tickets: list[KaizenTicket],
        restrictions: list[Restriction],
        escalated_tickets: list[KaizenTicket] | None = None,
    ):
        self.event = event
        self.tickets = tickets
        self.restrictions = restrictions
        self.escalated_tickets = escalated_tickets or []


class GembaIngestionService:
    def ingest_rdo_event(self, payload: dict[str, Any]) -> GembaIngestionResult:
        if not isinstance(payload, dict):
            raise ValueError("Payload JSON inválido.")

        tenant_id = self._resolve_tenant_id(payload)
        tenant = db.session.get(Tenant, tenant_id)
        if not tenant:
            raise ValueError(f"Tenant '{tenant_id}' não encontrado.")

        source_app = str(payload.get("source_app") or SOURCE_APP_DIARIO_OBRA).strip()
        event_type = (
            str(payload.get("event_type") or EVENT_TYPE_RDO_FINALIZED).strip().replace(".", "_")
        )
        event_date = self._parse_event_date(payload)

        event = GembaEvent(
            tenant_id=tenant_id,
            source_app=source_app,
            event_date=event_date,
            event_type=event_type,
            raw_payload=payload,
            processed_by_ai=False,
        )
        db.session.add(event)
        db.session.flush()

        # Relatório primeiro — Restriction referencia site_id / report_id.
        report = OperationalService().upsert_execution_report_from_rdo(
            tenant_id=tenant_id,
            event_id=event.id,
            event_date=event_date,
            payload=payload,
        )

        triage = AndonTriageService().create_records_from_event(
            event,
            operational_site_id=report.operational_site_id if report else None,
            daily_execution_report_id=report.id if report else None,
        )

        db.session.commit()
        return GembaIngestionResult(
            event=event,
            tickets=triage.tickets,
            restrictions=triage.restrictions,
            escalated_tickets=triage.escalated_tickets,
        )

    def ingest_inove_event(self, payload: dict[str, Any]) -> GembaIngestionResult:
        """Uma aula problemática vira registro. O Kaizen só nasce na repetição da turma.

        Severidade Critica abre ticket na hora. Sem turma identificada, fica só o
        registro. O chamador faz o commit. Tickets já gravados não são reescritos.
        """
        if not isinstance(payload, dict):
            raise ValueError("Payload JSON inválido.")

        tenant_id = self._resolve_tenant_id(payload)
        tenant = db.session.get(Tenant, tenant_id)
        if not tenant:
            raise ValueError(f"Tenant '{tenant_id}' não encontrado.")

        ocorrencia = str(payload.get("ocorrencia_tipo") or "").strip().lower()
        if ocorrencia not in ("interrompida", "substituicao"):
            raise ValueError("ocorrencia_tipo deve ser interrompida ou substituicao.")

        event_type = (
            EVENT_TYPE_AULA_INTERROMPIDA
            if ocorrencia == "interrompida"
            else EVENT_TYPE_AULA_SUBSTITUICAO
        )
        severity = str(payload.get("severity") or "").strip() or (
            "Alerta" if ocorrencia == "interrompida" else "Atencao"
        )
        site_id, site = self._site_for_tenant(payload.get("operational_site_id"), tenant_id)
        point_id = self._point_for_tenant(payload.get("gemba_point_id"), tenant_id, site_id)

        event = GembaEvent(
            tenant_id=tenant_id,
            source_app=SOURCE_APP_INOVE4US,
            event_date=self._parse_event_date(payload),
            event_type=event_type,
            raw_payload=payload,
            processed_by_ai=False,
        )
        db.session.add(event)
        db.session.flush()

        description = str(payload.get("description") or "").strip() or None
        title = str(payload.get("title") or "Aula com ocorrência").strip()[:255]
        restriction = Restriction(
            tenant_id=tenant_id,
            category=ocorrencia,
            title=title,
            description=description,
            origin_event_id=event.id,
            operational_site_id=site_id,
            gemba_point_id=point_id,
            occurrence_date=event.event_date,
        )
        db.session.add(restriction)
        db.session.flush()

        tickets: list[KaizenTicket] = []
        if point_id is not None and severity == "Critica":
            ticket = self._critical_ticket(
                tenant_id=tenant_id,
                event=event,
                site_id=site_id,
                point_id=point_id,
                title=title,
                description=description,
            )
            restriction.escalated_ticket_id = ticket.id
            db.session.flush()
            tickets.append(ticket)
        elif point_id is not None and site is not None:
            profile = resolve_gemba_profile(site.industry_type)
            recurrence = (profile or {}).get("recurrence") or {}
            if profile and recurrence.get("scope") == "point_any":
                outcome = GembaPointEscalationService().check_and_escalate(
                    point_id,
                    event.event_date,
                    restriction_id=restriction.id,
                    recurrence=recurrence,
                )
                if outcome.created and outcome.ticket is not None:
                    tickets.append(outcome.ticket)

        return GembaIngestionResult(
            event=event,
            tickets=tickets,
            restrictions=[restriction],
            escalated_tickets=list(tickets),
        )

    def _site_for_tenant(
        self, raw: Any, tenant_id: uuid.UUID
    ) -> tuple[uuid.UUID | None, OperationalSite | None]:
        site_id = self._optional_site_id(raw)
        if site_id is None:
            return None, None
        site = db.session.get(OperationalSite, site_id)
        if site is None or site.tenant_id != tenant_id:
            return None, None
        return site_id, site

    def _point_for_tenant(
        self,
        raw: Any,
        tenant_id: uuid.UUID,
        site_id: uuid.UUID | None,
    ) -> uuid.UUID | None:
        point_id = self._optional_site_id(raw)
        if point_id is None:
            return None
        point = db.session.get(GembaPoint, point_id)
        if point is None or point.tenant_id != tenant_id:
            return None
        if site_id is not None and point.operational_site_id != site_id:
            return None
        return point_id

    @staticmethod
    def _critical_ticket(
        *,
        tenant_id: uuid.UUID,
        event: GembaEvent,
        site_id: uuid.UUID | None,
        point_id: uuid.UUID,
        title: str,
        description: str | None,
    ) -> KaizenTicket:
        ticket = KaizenTicket(
            tenant_id=tenant_id,
            origin_event_id=event.id,
            operational_site_id=site_id,
            gemba_point_id=point_id,
            title=title,
            description=description,
            workflow_stage=STAGE_ALERTA,
            severity="Critica",
            root_cause_analysis=dict(DEFAULT_ROOT_CAUSE_ANALYSIS),
            is_operator_retrained=False,
        )
        db.session.add(ticket)
        db.session.flush()
        return ticket

    @staticmethod
    def _optional_site_id(raw: Any) -> uuid.UUID | None:
        if raw is None or str(raw).strip() == "":
            return None
        try:
            return uuid.UUID(str(raw).strip())
        except ValueError:
            return None

    @staticmethod
    def _resolve_tenant_id(payload: dict[str, Any]) -> uuid.UUID:
        raw = payload.get("tenant_id")
        if raw is None or str(raw).strip() == "":
            raise ValueError("Campo obrigatório: tenant_id.")
        try:
            return uuid.UUID(str(raw).strip())
        except ValueError as exc:
            raise ValueError("tenant_id inválido (UUID esperado).") from exc

    @staticmethod
    def _parse_event_date(payload: dict[str, Any]) -> date:
        raw = payload.get("event_date") or payload.get("log_date")
        if raw is None or str(raw).strip() == "":
            return date.today()

        text = str(raw).strip()
        try:
            if "T" in text:
                return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
            return date.fromisoformat(text[:10])
        except ValueError as exc:
            raise ValueError("event_date inválido (use ISO-8601, ex.: 2026-07-07).") from exc
