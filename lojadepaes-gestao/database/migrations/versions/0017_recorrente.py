"""Como o plano foi pago: renovação automática ou um mês (GESTAO-035).

Revision ID: 0017_recorrente
Revises: 0016_documento_cpf
Create Date: 2026-12-04

Só aditiva. `organizacoes.recorrente` fica nulo até o webhook
`CONTRACT_ACTIVATED` dizer se a cobrança renova sozinha.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0017_recorrente"
down_revision: Union[str, None] = "0016_documento_cpf"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("organizacoes", sa.Column("recorrente", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("organizacoes", "recorrente")
