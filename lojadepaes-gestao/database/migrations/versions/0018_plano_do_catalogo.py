"""O nível do plano passa a ser o do catálogo do Hub (GESTAO-036).

Revision ID: 0018_plano_do_catalogo
Revises: 0017_recorrente
Create Date: 2026-12-05

O criador pode publicar um nível novo. A trava que só aceitava os cinco
nomes antigos sai. A coluna cresce para caber o slug do Hub.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0018_plano_do_catalogo"
down_revision: Union[str, None] = "0017_recorrente"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_organizacoes_plano", "organizacoes", type_="check")
    op.alter_column(
        "organizacoes",
        "plano",
        existing_type=sa.String(20),
        type_=sa.String(64),
        existing_nullable=False,
        existing_server_default="gratuito",
    )


def downgrade() -> None:
    op.alter_column(
        "organizacoes",
        "plano",
        existing_type=sa.String(64),
        type_=sa.String(20),
        existing_nullable=False,
        existing_server_default="gratuito",
    )
    op.create_check_constraint(
        "ck_organizacoes_plano",
        "organizacoes",
        "plano IN ('gratuito','individual','site','rede','casa')",
    )
