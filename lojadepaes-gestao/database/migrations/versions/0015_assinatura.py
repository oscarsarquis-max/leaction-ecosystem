"""assinatura do Recipes: entrada por código, plano da padaria e webhook do Hub

Revision ID: 0015_assinatura
Revises: 0014_preco_manual
Create Date: 2026-12-02

GESTAO-030 (sem deploy neste ciclo; o deploy é o GESTAO-031):

- `organizacoes.cnpj` passa a ser opcional (continua único quando existe) e a
  organização ganha `plano` (padrão `gratuito`), `plano_valido_ate` e os dados
  da padaria (`razao_social`, `endereco`, `telefone`, `responsavel`).
- A `boulangerie` e a `demo` ficam com o plano `casa` (isento).
- `usuarios.senha_hash` passa a ser opcional: a entrada é por código de e-mail.
- Tabelas novas: `codigos_acesso`, `assinaturas_pendentes` e
  `hub_webhooks_processados` (idempotência do webhook).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0015_assinatura"
down_revision: Union[str, None] = "0014_preco_manual"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- organizações: CNPJ opcional, plano e dados da padaria -------------------
    op.alter_column("organizacoes", "cnpj", existing_type=sa.String(14), nullable=True)
    op.add_column(
        "organizacoes",
        sa.Column("plano", sa.String(20), nullable=False, server_default="gratuito"),
    )
    op.add_column("organizacoes", sa.Column("plano_valido_ate", sa.DateTime(timezone=True)))
    op.add_column("organizacoes", sa.Column("razao_social", sa.String(200)))
    op.add_column("organizacoes", sa.Column("endereco", sa.String(300)))
    op.add_column("organizacoes", sa.Column("telefone", sa.String(40)))
    op.add_column("organizacoes", sa.Column("responsavel", sa.String(160)))
    op.create_check_constraint(
        "ck_organizacoes_plano",
        "organizacoes",
        "plano IN ('gratuito','individual','site','rede','casa')",
    )
    # Isentas: a Loja de Pães (Boulangerie) e a Padaria Modelo (demonstração).
    op.execute(
        "UPDATE organizacoes SET plano = 'casa' WHERE nome_curto IN ('boulangerie', 'demo')"
    )

    # --- usuários: a senha deixa de ser obrigatória ------------------------------
    op.alter_column("usuarios", "senha_hash", existing_type=sa.Text(), nullable=True)

    # --- código de entrada por e-mail --------------------------------------------
    op.create_table(
        "codigos_acesso",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(200), nullable=False),
        sa.Column("codigo_hash", sa.String(64), nullable=False),
        sa.Column("tentativas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ip", sa.String(80)),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_codigos_acesso_email_criado", "codigos_acesso", ["email", "criado_em"])

    # --- intenção de assinar (clique em "Assinar" → vitrine do Hub) --------------
    op.create_table(
        "assinaturas_pendentes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organizacao_id",
            sa.Uuid(),
            sa.ForeignKey("organizacoes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(200), nullable=False),
        sa.Column(
            "criada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_assinaturas_pendentes_email", "assinaturas_pendentes", ["email", "criada_em"]
    )

    # --- idempotência do webhook do Hub -------------------------------------------
    op.create_table(
        "hub_webhooks_processados",
        sa.Column("idempotency_key", sa.String(256), primary_key=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column(
            "processado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_table("hub_webhooks_processados")
    op.drop_index("ix_assinaturas_pendentes_email", table_name="assinaturas_pendentes")
    op.drop_table("assinaturas_pendentes")
    op.drop_index("ix_codigos_acesso_email_criado", table_name="codigos_acesso")
    op.drop_table("codigos_acesso")
    op.alter_column("usuarios", "senha_hash", existing_type=sa.Text(), nullable=False)
    op.execute(
        "UPDATE organizacoes SET plano = 'gratuito' WHERE nome_curto IN ('boulangerie', 'demo')"
    )
    op.drop_constraint("ck_organizacoes_plano", "organizacoes", type_="check")
    op.drop_column("organizacoes", "responsavel")
    op.drop_column("organizacoes", "telefone")
    op.drop_column("organizacoes", "endereco")
    op.drop_column("organizacoes", "razao_social")
    op.drop_column("organizacoes", "plano_valido_ate")
    op.drop_column("organizacoes", "plano")
    op.alter_column("organizacoes", "cnpj", existing_type=sa.String(14), nullable=False)
