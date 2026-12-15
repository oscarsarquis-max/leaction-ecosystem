"""Chaves por organização. Sem linha, a chave fica desligada.

Revision ID: 0020_funcoes
Revises: 0019_umidade
Create Date: 2026-12-15

Só cria uma tabela. Não altera coluna nem linha que já existe.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020_funcoes"
down_revision: Union[str, None] = "0019_umidade"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organizacao_funcoes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "organizacao_id",
            sa.Uuid(),
            sa.ForeignKey("organizacoes.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("chave", sa.String(40), nullable=False),
        sa.Column("ligada", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("organizacao_id", "chave", name="uq_organizacao_funcoes_chave"),
        sa.CheckConstraint(
            "chave IN ('ficha_tecnica', 'precos_duplos', 'menu_novo')",
            name="ck_organizacao_funcoes_chave",
        ),
    )


def downgrade() -> None:
    op.drop_table("organizacao_funcoes")
