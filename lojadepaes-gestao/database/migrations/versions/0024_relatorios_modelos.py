"""Relatórios personalizados. Tabela nova; nenhuma linha antiga muda.

Revision ID: 0024_relatorios_modelos
Revises: 0023_vendas_dia
Create Date: 2026-12-16
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0024_relatorios_modelos"
down_revision: Union[str, None] = "0023_vendas_dia"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "relatorios_modelos",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organizacao_id", sa.Uuid(), nullable=False, index=True),
        sa.Column("titulo", sa.String(80), nullable=False),
        sa.Column("periodicidade", sa.String(12), nullable=False),
        sa.Column("campos", postgresql.JSONB(), nullable=False),
        sa.Column("agrupar", sa.String(12), nullable=False),
        sa.Column("grafico", sa.String(12), nullable=False),
        sa.Column("papeis", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("criado_por", sa.Uuid(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("apagado_em", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["organizacao_id"], ["organizacoes.id"], name="fk_relatorios_modelos_organizacao"),
        sa.ForeignKeyConstraint(["criado_por"], ["usuarios.id"], name="fk_relatorios_modelos_criado_por"),
        sa.CheckConstraint(
            "char_length(btrim(titulo)) BETWEEN 1 AND 80",
            name="ck_relatorios_modelos_titulo",
        ),
        sa.CheckConstraint(
            "periodicidade IN ('diaria','semanal','mensal','livre')",
            name="ck_relatorios_modelos_periodicidade",
        ),
        sa.CheckConstraint(
            "agrupar IN ('nenhum','familia','produto','fornada')",
            name="ck_relatorios_modelos_agrupar",
        ),
        sa.CheckConstraint("grafico IN ('barras','linha')", name="ck_relatorios_modelos_grafico"),
        sa.CheckConstraint("'dono' = ANY (papeis)", name="ck_relatorios_modelos_dono"),
    )
    op.create_index(
        "ix_relatorios_modelos_org_apagado",
        "relatorios_modelos",
        ["organizacao_id", "apagado_em"],
    )


def downgrade() -> None:
    op.drop_index("ix_relatorios_modelos_org_apagado", table_name="relatorios_modelos")
    op.drop_table("relatorios_modelos")
