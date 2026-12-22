from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.escopo import OrgScoped

PAPEIS = ("dono", "operador", "somente_leitura")


class Organizacao(Base):
    """O cliente. Os dados operacionais pertencem a ela, não ao dono do sistema."""

    __tablename__ = "organizacoes"
    __table_args__ = (
        CheckConstraint("cnpj ~ '^[0-9A-Z]{12}[0-9]{2}$'", name="ck_organizacoes_cnpj"),
        CheckConstraint(
            "cpf IS NULL OR cpf ~ '^[0-9]{11}$'",
            name="ck_organizacoes_cpf",
        ),
        CheckConstraint("nome_curto = lower(nome_curto)", name="ck_organizacoes_nome_curto"),
        CheckConstraint("segmento IN ('padaria','restaurante')", name="ck_organizacoes_segmento"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    nome: Mapped[str] = mapped_column(String(160), nullable=False)
    nome_curto: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    # Opcional desde a 0015: a padaria pode informar depois. Único quando existe.
    cnpj: Mapped[str | None] = mapped_column(String(14), unique=True)
    # Pessoa física (GESTAO-034). Único quando existe. Nunca vai para a sessão nem ao Hub.
    cpf: Mapped[str | None] = mapped_column(String(11), unique=True)
    fonte_loja: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Nível vindo do catálogo do Hub (`direitos.nivel`). `casa` é isento e não vem do criador.
    plano: Mapped[str] = mapped_column(
        String(64), nullable=False, default="gratuito", server_default="gratuito"
    )
    plano_valido_ate: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # GESTAO-035: true = renovação automática; false = pago por período; null = ainda não veio do Hub.
    recorrente: Mapped[bool | None] = mapped_column(Boolean)
    # Dados da padaria para contratar (Gestão › Plano). Nulos até a pessoa completar.
    razao_social: Mapped[str | None] = mapped_column(String(200))
    endereco: Mapped[str | None] = mapped_column(String(300))
    telefone: Mapped[str | None] = mapped_column(String(40))
    responsavel: Mapped[str | None] = mapped_column(String(160))
    # A 1ª visita a Produtos oferece famílias. Apagar as sugestões não as cria de novo.
    familias_sugestoes_dispensadas: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    email_contato: Mapped[str | None] = mapped_column(String(200))
    # RECIPO-10: padaria (padrão) ou restaurante. As contas não mudam; só as sementes e os campos de panificação.
    segmento: Mapped[str] = mapped_column(
        String(20), nullable=False, default="padaria", server_default="padaria"
    )
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Membro(Base):
    """Liga usuário, organização e papel (dono, operador ou somente leitura)."""

    __tablename__ = "membros"
    __table_args__ = (
        UniqueConstraint("usuario_id", "organizacao_id", name="uq_membros_usuario_org"),
        CheckConstraint("papel IN ('dono','operador','somente_leitura')", name="ck_membros_papel"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    usuario_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False
    )
    organizacao_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizacoes.id"), nullable=False, index=True
    )
    papel: Mapped[str] = mapped_column(String(20), nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class OrganizacaoFuncao(OrgScoped, Base):
    """Chave ligada ou não para uma organização. Sem linha, a chave está desligada."""

    __tablename__ = "organizacao_funcoes"
    __table_args__ = (
        UniqueConstraint("organizacao_id", "chave", name="uq_organizacao_funcoes_chave"),
        CheckConstraint(
            "chave IN ('ficha_tecnica', 'precos_duplos', 'menu_novo')",
            name="ck_organizacao_funcoes_chave",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    chave: Mapped[str] = mapped_column(String(40), nullable=False)
    ligada: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
