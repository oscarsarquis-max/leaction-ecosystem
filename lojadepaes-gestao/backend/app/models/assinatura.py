"""Assinatura do Recipes (GESTAO-030): código de entrada, intenção de assinar e webhook do Hub."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CodigoAcesso(Base):
    """Código de entrada enviado por e-mail. Um ativo por e-mail; o novo substitui o anterior.

    Só o HMAC do código fica guardado (como o token de sessão). `tentativas` conta os erros
    de digitação; `ip` alimenta o limite de pedidos por IP.
    """

    __tablename__ = "codigos_acesso"
    __table_args__ = (Index("ix_codigos_acesso_email_criado", "email", "criado_em"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(200), nullable=False)
    codigo_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    tentativas: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ip: Mapped[str | None] = mapped_column(String(80))
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    usado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AssinaturaPendente(Base):
    """Intenção de assinar: quem clicou em "Assinar" e foi para a vitrine do Hub.

    É assim que o webhook `CONTRACT_ACTIVATED` descobre qual organização trocou de plano.
    """

    __tablename__ = "assinaturas_pendentes"
    __table_args__ = (Index("ix_assinaturas_pendentes_email", "email", "criada_em"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organizacao_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizacoes.id", ondelete="CASCADE"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(200), nullable=False)
    criada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HubWebhookProcessado(Base):
    """Idempotência do webhook do Hub: a chave entra uma vez e o evento não se repete."""

    __tablename__ = "hub_webhooks_processados"

    idempotency_key: Mapped[str] = mapped_column(String(256), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    processado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
