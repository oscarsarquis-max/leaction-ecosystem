"""Modelos do módulo operacional — unidades, planejamento e execução Gemba."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models import db


class IndustryType(str, enum.Enum):
    CONSTRUCAO = "Construcao"
    VAREJO = "Varejo"
    TI = "TI"
    TELECOM = "Telecom"
    INDUSTRIAL = "Industrial"
    EDUCACAO = "Educacao"
    SAUDE = "Saude"
    OUTRO = "Outro"


INDUSTRY_CONSTRUCAO = IndustryType.CONSTRUCAO.value


class OperationalSite(db.Model):
    """Unidade operacional do tenant — espelhada no satélite quando aplicável."""

    __tablename__ = "operational_sites"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str | None] = mapped_column(String(512))
    # VARCHAR (não enum nativo PostgreSQL) — aceita valores legados e novos sem migração destrutiva.
    industry_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default=INDUSTRY_CONSTRUCAO
    )
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    organizational_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    satellite_site_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # Instituição do inove4us (instituicao_b2b_id). Só leitura na origem; o vínculo mora aqui.
    inove_instituicao_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Cache legado do planejamento semanal { "YYYY-MM-DD": "meta..." } — não remover.
    weekly_goals: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def to_dict(self) -> dict[str, Any]:
        industry = str(self.industry_type or INDUSTRY_CONSTRUCAO)
        return {
            "id": str(self.id),
            "tenant_id": str(self.tenant_id),
            "name": self.name,
            "location": self.location,
            "industry_type": industry,
            "manager_id": str(self.manager_id) if self.manager_id else None,
            "organizational_unit_id": (
                str(self.organizational_unit_id) if self.organizational_unit_id else None
            ),
            "satellite_site_id": self.satellite_site_id,
            "inove_instituicao_id": self.inove_instituicao_id,
            "is_active": self.is_active,
            "weekly_goals": self.weekly_goals or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


NON_COMPLETION_CAUSES = (
    "Falta de substituto",
    "Equipamento",
    "Internet",
    "Reunião extra",
    "Evento da escola",
    "Aula interrompida",
    "Outro",
)


class WeeklyCommitment(db.Model):
    """Compromisso diário estruturado do planejamento semanal (Last Planner System).

    Cada linha é UMA tarefa prometida para UMA unidade em UMA data. Múltiplas linhas
    por (site, date) representam múltiplos compromissos do mesmo dia.
    """

    __tablename__ = "weekly_commitments"
    __table_args__ = (
        Index(
            "ix_weekly_commitments_tenant_site_date",
            "tenant_id",
            "operational_site_id",
            "commitment_date",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    operational_site_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("operational_sites.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    commitment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Null = ainda não avaliado. Preenchido pelo Sprint 3 (cálculo de PPC).
    is_completed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    responsible_professional_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("professionals.id", ondelete="SET NULL"),
        nullable=True,
    )
    responsible_name: Mapped[str | None] = mapped_column(String(160))
    non_completion_cause: Mapped[str | None] = mapped_column(String(40))
    non_completion_note: Mapped[str | None] = mapped_column(String(240))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "tenant_id": str(self.tenant_id),
            "operational_site_id": str(self.operational_site_id),
            "date": self.commitment_date.isoformat(),
            "description": self.description,
            "sequence": self.sequence,
            "is_completed": self.is_completed,
            "responsible_professional_id": (
                str(self.responsible_professional_id) if self.responsible_professional_id else None
            ),
            "responsible_name": self.responsible_name,
            "non_completion_cause": self.non_completion_cause,
            "non_completion_note": self.non_completion_note,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class DailyExecutionReport(db.Model):
    """Consolidação bottom-up da Daily Ágil assinada no satélite."""

    __tablename__ = "daily_execution_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    operational_site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("operational_sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    gemba_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    report_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    sprint_daily_goal: Mapped[str | None] = mapped_column(Text)
    goal_achieved: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    impediment_details: Mapped[str | None] = mapped_column(Text)
    mitigation_action: Mapped[str | None] = mapped_column(Text)
    preventive_action: Mapped[str | None] = mapped_column(Text)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def to_dict(self) -> dict[str, Any]:
        site_id = str(self.operational_site_id) if self.operational_site_id else None
        return {
            "id": str(self.id),
            "tenant_id": str(self.tenant_id),
            "site_id": site_id,
            "operational_site_id": site_id,
            "gemba_event_id": str(self.gemba_event_id) if self.gemba_event_id else None,
            "date": self.report_date.isoformat(),
            "report_date": self.report_date.isoformat(),
            "sprint_daily_goal": self.sprint_daily_goal,
            "goal_achieved": self.goal_achieved,
            "impediment_details": self.impediment_details,
            "mitigation_action": self.mitigation_action,
            "preventive_action": self.preventive_action,
            "raw_payload": self.raw_payload,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
