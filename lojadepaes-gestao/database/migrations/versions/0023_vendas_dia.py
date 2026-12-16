"""Vendas do dia, lançadas no Recipo. Tabela nova; nenhuma linha antiga muda.

Revision ID: 0023_vendas_dia
Revises: 0022_concluir_e_minimo
Create Date: 2026-12-16
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0023_vendas_dia"
down_revision: Union[str, None] = "0022_concluir_e_minimo"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "vendas_dia",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organizacao_id", sa.Uuid(), nullable=False, index=True),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("produto_id", sa.Uuid(), nullable=False),
        sa.Column("vendido", sa.Numeric(12, 3), nullable=False),
        sa.Column("preco_unitario", sa.Numeric(12, 2), nullable=False),
        sa.Column("lancado_por", sa.Uuid(), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["organizacao_id"], ["organizacoes.id"], name="fk_vendas_dia_organizacao"),
        sa.ForeignKeyConstraint(["produto_id"], ["produtos.id"], name="fk_vendas_dia_produto"),
        sa.ForeignKeyConstraint(["lancado_por"], ["usuarios.id"], name="fk_vendas_dia_lancado_por"),
        sa.UniqueConstraint("organizacao_id", "data", "produto_id", name="uq_vendas_dia_org_data_produto"),
        sa.CheckConstraint("vendido >= 0", name="ck_vendas_dia_vendido"),
        sa.CheckConstraint("preco_unitario >= 0", name="ck_vendas_dia_preco"),
    )


def downgrade() -> None:
    op.drop_table("vendas_dia")
