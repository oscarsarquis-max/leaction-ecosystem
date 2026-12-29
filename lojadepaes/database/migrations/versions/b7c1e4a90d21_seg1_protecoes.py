"""SEG1: prazo do Pix autoaceito, limite por rede e conta de teste.

Revision ID: b7c1e4a90d21
Revises: a1e9c4b70d28
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b7c1e4a90d21"
down_revision: Union[str, Sequence[str], None] = "a1e9c4b70d28"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schedule_settings",
        sa.Column(
            "pix_unpaid_timeout_minutes",
            sa.Integer(),
            nullable=False,
            server_default="120",
        ),
    )
    op.create_check_constraint(
        "ck_schedule_settings_pix_timeout",
        "schedule_settings",
        "pix_unpaid_timeout_minutes BETWEEN 15 AND 1440",
    )
    op.create_table(
        "network_rate_hits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("scope", sa.String(length=40), nullable=False),
        sa.Column("client_host", sa.String(length=80), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_network_rate_hits_scope_host_created",
        "network_rate_hits",
        ["scope", "client_host", "created_at"],
    )
    op.add_column(
        "customer_accounts",
        sa.Column("is_test", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "customer_accounts",
        sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("customer_accounts", "disabled_at")
    op.drop_column("customer_accounts", "is_test")
    op.drop_index("ix_network_rate_hits_scope_host_created", table_name="network_rate_hits")
    op.drop_table("network_rate_hits")
    op.drop_constraint("ck_schedule_settings_pix_timeout", "schedule_settings", type_="check")
    op.drop_column("schedule_settings", "pix_unpaid_timeout_minutes")
