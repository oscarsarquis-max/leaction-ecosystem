"""Clientes, fornecedores e a composição do kit. Tudo opcional e por organização."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.escopo import OrgScoped
from app.models.produtos import _agora, _pk


class Fornecedor(OrgScoped, Base):
    __tablename__ = "fornecedores"
    __table_args__ = (
        UniqueConstraint("organizacao_id", "nome_normalizado", name="uq_fornecedores_org_nome"),
        CheckConstraint(
            "documento IS NULL OR documento ~ '^[0-9]{11}$' OR documento ~ '^[0-9]{14}$'",
            name="ck_fornecedores_documento",
        ),
    )

    id: Mapped[UUID] = _pk()
    nome: Mapped[str] = mapped_column(String(160), nullable=False)
    nome_normalizado: Mapped[str] = mapped_column(String(160), nullable=False)
    documento: Mapped[str | None] = mapped_column(String(14))
    contato: Mapped[str | None] = mapped_column(String(120))
    telefone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(160))
    prazo_entrega: Mapped[str | None] = mapped_column(String(80))
    observacao: Mapped[str | None] = mapped_column(Text)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    criado_em: Mapped[datetime] = _agora()


class Cliente(OrgScoped, Base):
    __tablename__ = "clientes"
    __table_args__ = (
        UniqueConstraint("organizacao_id", "nome_normalizado", name="uq_clientes_org_nome"),
        CheckConstraint("tipo IN ('balcao', 'revenda')", name="ck_clientes_tipo"),
        CheckConstraint(
            "documento IS NULL OR documento ~ '^[0-9]{11}$' OR documento ~ '^[0-9]{14}$'",
            name="ck_clientes_documento",
        ),
    )

    id: Mapped[UUID] = _pk()
    nome: Mapped[str] = mapped_column(String(160), nullable=False)
    nome_normalizado: Mapped[str] = mapped_column(String(160), nullable=False)
    documento: Mapped[str | None] = mapped_column(String(14))
    tipo: Mapped[str] = mapped_column(String(12), nullable=False, default="balcao", server_default="balcao")
    contato: Mapped[str | None] = mapped_column(String(120))
    telefone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(160))
    entrega: Mapped[str | None] = mapped_column(Text)
    observacao: Mapped[str | None] = mapped_column(Text)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    criado_em: Mapped[datetime] = _agora()


class KitItem(OrgScoped, Base):
    __tablename__ = "kit_itens"
    __table_args__ = (
        UniqueConstraint("kit_id", "item_id", name="uq_kit_itens_par"),
        CheckConstraint("quantidade > 0", name="ck_kit_itens_quantidade"),
        CheckConstraint("kit_id <> item_id", name="ck_kit_itens_distinto"),
    )

    id: Mapped[UUID] = _pk()
    kit_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("produtos.id"), nullable=False, index=True)
    item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("produtos.id"), nullable=False)
    quantidade: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    ordem: Mapped[int] = mapped_column(Integer, nullable=False)
