"""CPF opcional na organização (pessoa física)

Revision ID: 0016_documento_cpf
Revises: 0015_assinatura
Create Date: 2026-12-03

GESTAO-034: só aditiva. `organizacoes.cpf` (11 dígitos, opcional, único quando
existe). A coluna `cnpj` não muda.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0016_documento_cpf"
down_revision: Union[str, None] = "0015_assinatura"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("organizacoes", sa.Column("cpf", sa.String(length=11), nullable=True))
    op.create_check_constraint(
        "ck_organizacoes_cpf",
        "organizacoes",
        "cpf IS NULL OR cpf ~ '^[0-9]{11}$'",
    )
    op.create_index("uq_organizacoes_cpf", "organizacoes", ["cpf"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_organizacoes_cpf", table_name="organizacoes")
    op.drop_constraint("ck_organizacoes_cpf", "organizacoes", type_="check")
    op.drop_column("organizacoes", "cpf")
