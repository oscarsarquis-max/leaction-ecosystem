"""Conclusão da ordem e estoque mínimo. Colunas opcionais; nenhuma linha muda.

Revision ID: 0022_concluir_e_minimo
Revises: 0021_ficha_completa
Create Date: 2026-12-16
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0022_concluir_e_minimo"
down_revision: Union[str, None] = "0021_ficha_completa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("ordens_producao", sa.Column("unidades_produzidas", sa.Integer(), nullable=True))
    op.add_column("ordens_producao", sa.Column("concluida_em", sa.DateTime(timezone=True), nullable=True))
    op.add_column("ordens_producao", sa.Column("concluida_por", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_ordens_producao_concluida_por",
        "ordens_producao",
        "usuarios",
        ["concluida_por"],
        ["id"],
    )
    op.create_check_constraint(
        "ck_ordens_produzidas",
        "ordens_producao",
        "unidades_produzidas IS NULL OR unidades_produzidas >= 0",
    )

    op.add_column("ingredientes", sa.Column("reposicao_dias", sa.Integer(), nullable=True))
    op.add_column("ingredientes", sa.Column("minimo_manual", sa.Numeric(18, 4), nullable=True))
    op.create_check_constraint(
        "ck_ingredientes_reposicao_dias",
        "ingredientes",
        "reposicao_dias IS NULL OR (reposicao_dias BETWEEN 1 AND 90)",
    )
    op.create_check_constraint(
        "ck_ingredientes_minimo_manual",
        "ingredientes",
        "minimo_manual IS NULL OR minimo_manual >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_ingredientes_minimo_manual", "ingredientes", type_="check")
    op.drop_constraint("ck_ingredientes_reposicao_dias", "ingredientes", type_="check")
    op.drop_column("ingredientes", "minimo_manual")
    op.drop_column("ingredientes", "reposicao_dias")

    op.drop_constraint("ck_ordens_produzidas", "ordens_producao", type_="check")
    op.drop_constraint("fk_ordens_producao_concluida_por", "ordens_producao", type_="foreignkey")
    op.drop_column("ordens_producao", "concluida_por")
    op.drop_column("ordens_producao", "concluida_em")
    op.drop_column("ordens_producao", "unidades_produzidas")
