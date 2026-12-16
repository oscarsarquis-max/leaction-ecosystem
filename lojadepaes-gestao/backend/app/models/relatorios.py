"""Vendas lançadas no fechamento do dia. Não lê a Loja e não move estoque."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.escopo import OrgScoped


class VendaDia(OrgScoped, Base):
    __tablename__ = "vendas_dia"
    __table_args__ = (
        UniqueConstraint("organizacao_id", "data", "produto_id", name="uq_vendas_dia_org_data_produto"),
        CheckConstraint("vendido >= 0", name="ck_vendas_dia_vendido"),
        CheckConstraint("preco_unitario >= 0", name="ck_vendas_dia_preco"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    data: Mapped[date] = mapped_column(Date, nullable=False)
    produto_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("produtos.id"), nullable=False)
    vendido: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    preco_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    lancado_por: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("usuarios.id"), nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RelatorioModelo(OrgScoped, Base):
    """Modelo de relatório personalizado. `apagado_em` é a exclusão lógica."""

    __tablename__ = "relatorios_modelos"
    __table_args__ = (
        CheckConstraint("char_length(btrim(titulo)) BETWEEN 1 AND 80", name="ck_relatorios_modelos_titulo"),
        CheckConstraint(
            "periodicidade IN ('diaria','semanal','mensal','livre')",
            name="ck_relatorios_modelos_periodicidade",
        ),
        CheckConstraint(
            "agrupar IN ('nenhum','familia','produto','fornada')",
            name="ck_relatorios_modelos_agrupar",
        ),
        CheckConstraint("grafico IN ('barras','linha')", name="ck_relatorios_modelos_grafico"),
        CheckConstraint("'dono' = ANY (papeis)", name="ck_relatorios_modelos_dono"),
        Index("ix_relatorios_modelos_org_apagado", "organizacao_id", "apagado_em"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    titulo: Mapped[str] = mapped_column(String(80), nullable=False)
    periodicidade: Mapped[str] = mapped_column(String(12), nullable=False)
    campos: Mapped[list] = mapped_column(JSONB, nullable=False)
    agrupar: Mapped[str] = mapped_column(String(12), nullable=False)
    grafico: Mapped[str] = mapped_column(String(12), nullable=False)
    papeis: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    criado_por: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("usuarios.id"), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    apagado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
