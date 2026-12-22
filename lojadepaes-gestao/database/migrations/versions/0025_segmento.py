"""Tipo de negócio da organização. Coluna nova; as organizações existentes ficam padaria.

Revision ID: 0025_segmento
Revises: 0024_relatorios_modelos
Create Date: 2026-12-22
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0025_segmento"
down_revision: Union[str, None] = "0024_relatorios_modelos"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "organizacoes",
        sa.Column("segmento", sa.String(20), nullable=False, server_default="padaria"),
    )
    op.create_check_constraint(
        "ck_organizacoes_segmento",
        "organizacoes",
        "segmento IN ('padaria','restaurante')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_organizacoes_segmento", "organizacoes", type_="check")
    op.drop_column("organizacoes", "segmento")
