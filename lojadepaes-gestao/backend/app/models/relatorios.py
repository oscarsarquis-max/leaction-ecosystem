"""Vendas lançadas no fechamento do dia. Não lê a Loja e não move estoque."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    UniqueConstraint,
    Uuid,
    func,
)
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
