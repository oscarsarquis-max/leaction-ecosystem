"""Referência do setor. A baseline copiada da ctdi_refb não se altera."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models import db

BENCHMARK_MIN_N = 5
DEFAULT_PRIOR_WEIGHT = 5


class SectorBenchmarkBaseline(db.Model):
    """Cópia fiel da ctdi_refb. Insert-only: o trigger recusa UPDATE e DELETE."""

    __tablename__ = "sector_benchmark_baseline"

    id_refb: Mapped[int] = mapped_column(Integer, primary_key=True)
    setr_refb: Mapped[str] = mapped_column(String(100), nullable=False)
    id_dime: Mapped[int] = mapped_column(Integer, nullable=False)
    id_doma: Mapped[int] = mapped_column(Integer, nullable=False)
    id_movi: Mapped[int] = mapped_column(Integer, nullable=False)
    grad_refb: Mapped[str] = mapped_column(String(64), nullable=False)
    lower_bound: Mapped[float] = mapped_column(Float, nullable=False)
    upper_bound: Mapped[float] = mapped_column(Float, nullable=False)
    lower_inclusive: Mapped[bool] = mapped_column(Boolean, nullable=False)
    upper_inclusive: Mapped[bool] = mapped_column(Boolean, nullable=False)
    dimension_key: Mapped[str] = mapped_column(String(8), nullable=False)
    domain_key: Mapped[str] = mapped_column(String(8), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class SectorBenchmarkPrior(db.Model):
    """Ajuste do sysadmin. Cada mudança é uma linha nova; a baseline fica intacta."""

    __tablename__ = "sector_benchmark_priors"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    framework_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("frameworks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dimension_key: Mapped[str] = mapped_column(String(8), nullable=False)
    domain_key: Mapped[str | None] = mapped_column(String(8), nullable=True)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    weight_k: Mapped[int] = mapped_column(Integer, nullable=False, default=DEFAULT_PRIOR_WEIGHT)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SectorBenchmarkSnapshot(db.Model):
    __tablename__ = "sector_benchmark_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    framework_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("frameworks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    n_companies: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trigger: Mapped[str] = mapped_column(String(32), nullable=False)


class SectorBenchmarkCell(db.Model):
    """Uma linha por dimensão (domain_key nulo) ou por célula, dentro de um snapshot."""

    __tablename__ = "sector_benchmark_cells"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sector_benchmark_snapshots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dimension_key: Mapped[str] = mapped_column(String(8), nullable=False)
    domain_key: Mapped[str | None] = mapped_column(String(8), nullable=True)
    n: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mean: Mapped[float | None] = mapped_column(Float, nullable=True)
    std: Mapped[float | None] = mapped_column(Float, nullable=True)
    p25: Mapped[float | None] = mapped_column(Float, nullable=True)
    p50: Mapped[float | None] = mapped_column(Float, nullable=True)
    p75: Mapped[float | None] = mapped_column(Float, nullable=True)
    prior_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    published_median: Mapped[float] = mapped_column(Float, nullable=False)
