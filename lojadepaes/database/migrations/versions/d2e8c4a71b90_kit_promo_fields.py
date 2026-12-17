"""Campos aditivos do kit promocional em products.

Revision ID: d2e8c4a71b90
Revises: a8c1d9e24f70
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d2e8c4a71b90"
down_revision: Union[str, Sequence[str], None] = "a8c1d9e24f70"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("kind", sa.String(length=10), nullable=False, server_default="bread"),
    )
    op.add_column("products", sa.Column("promo_theme", sa.String(length=20), nullable=True))
    op.add_column(
        "products",
        sa.Column("kit_eligible", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_check_constraint("ck_products_kind", "products", "kind IN ('bread', 'kit')")
    op.create_check_constraint(
        "ck_products_promo_theme",
        "products",
        "promo_theme IS NULL OR promo_theme IN ('natal', 'padrao')",
    )
    op.execute("UPDATE products SET kit_eligible = false WHERE name ILIKE '%focaccia%'")


def downgrade() -> None:
    op.drop_constraint("ck_products_promo_theme", "products", type_="check")
    op.drop_constraint("ck_products_kind", "products", type_="check")
    op.drop_column("products", "kit_eligible")
    op.drop_column("products", "promo_theme")
    op.drop_column("products", "kind")
