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
    KaizenTicket,
    Restriction,
)
from app.models.operational_models import OperationalSite
from app.services.andon_triage_service import AndonTriageService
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
        """Irmão de ingest_rdo_event: uma aula problemática do inove4us vira Gemba.

        Não grava relatório de obra. A severidade vem pronta no payload
        (decisão revisável: substituição=Atencao, interrompida=Alerta).
        A recorrência usa RestrictionEscalationService, o mesmo limiar dos outros Gembas.
        O chamador faz o commit.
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
        site_id = self._optional_site_id(payload.get("operational_site_id"))
        if site_id is not None:
            site = db.session.get(OperationalSite, site_id)
            if site is None or site.tenant_id != tenant_id:
                site_id = None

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
        ticket = KaizenTicket(
            tenant_id=tenant_id,
            origin_event_id=event.id,
            operational_site_id=site_id,
            title=title,
            description=description,
            workflow_stage=STAGE_ALERTA,
            severity=severity[:16],
            root_cause_analysis=dict(DEFAULT_ROOT_CAUSE_ANALYSIS),
            is_operator_retrained=False,
        )
        restriction = Restriction(
            tenant_id=tenant_id,
            category=ocorrencia,
            title=title,
            description=description,
            origin_event_id=event.id,
            operational_site_id=site_id,
            occurrence_date=event.event_date,
        )
        db.session.add(ticket)
        db.session.add(restriction)
        db.session.flush()

        escalated = RestrictionEscalationService().check_and_escalate(
            tenant_id=tenant_id,
            operational_site_id=site_id,
            category=ocorrencia,
            reference_date=event.event_date,
        )
        return GembaIngestionResult(
            event=event,
            tickets=[ticket],
            restrictions=[restriction],
            escalated_tickets=[escalated] if escalated else [],
        )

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
