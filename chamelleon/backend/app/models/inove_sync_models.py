"""Cursor da leitura do inove4us. Mora no Chamelleon; a origem não é alterada."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models import db


class InoveSyncCursor(db.Model):
    """Último id_evento já visto, por instituição."""

    __tablename__ = "inove_sync_cursors"

    instituicao_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_event_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class InoveSyncedLesson(db.Model):
    """Aula já considerada. Impede ticket duplicado e guarda o caso sem site."""

    __tablename__ = "inove_synced_lessons"
    __table_args__ = (UniqueConstraint("source_event_id", name="uq_inove_synced_lessons_event"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_event_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    instituicao_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    operational_site_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("operational_sites.id", ondelete="SET NULL"),
        nullable=True,
    )
    gemba_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("gemba_events.id", ondelete="SET NULL"),
        nullable=True,
    )
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class GembaWeeklyLesson(db.Model):
    """Contagem semanal de aulas de uma turma. Sem conteúdo de aula nem dado de aluno."""

    __tablename__ = "gemba_weekly_lessons"
    __table_args__ = (
        UniqueConstraint(
            "gemba_point_id",
            "week_start",
            name="uq_gemba_weekly_lessons_point_week",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    gemba_point_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("gemba_points.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    planned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    given: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    with_active_method: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    interrupted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    substitutions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class GembaLesson(db.Model):
    """Uma aula de uma turma, num dia. Sem relato, aluno ou conteúdo."""

    __tablename__ = "gemba_lessons"
    __table_args__ = (
        UniqueConstraint("tenant_id", "external_lesson_id", name="uq_gemba_lessons_external"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    gemba_point_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("gemba_points.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    external_lesson_id: Mapped[str] = mapped_column(String(64), nullable=False)
    lesson_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    discipline_name: Mapped[str | None] = mapped_column(String(160))
    teacher_name: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="planejado")
    active_method: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    method_name: Mapped[str | None] = mapped_column(String(160))
    occurrence_type: Mapped[str | None] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
