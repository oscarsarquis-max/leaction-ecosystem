"""Horários dos avisos de Hoje e amanhã. Não apaga pedido.

Revision ID: a1e9c4b70d28
Revises: d2e8c4a71b90
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1e9c4b70d28"
down_revision: Union[str, Sequence[str], None] = "d2e8c4a71b90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schedule_settings",
        sa.Column("reminder_evening_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "schedule_settings",
        sa.Column("reminder_evening_time", sa.String(length=5), nullable=False, server_default="20:00"),
    )
    op.add_column(
        "schedule_settings",
        sa.Column("reminder_morning_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "schedule_settings",
        sa.Column("reminder_morning_time", sa.String(length=5), nullable=False, server_default="06:00"),
    )
    op.add_column(
        "schedule_settings",
        sa.Column("reminder_before_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "schedule_settings",
        sa.Column("reminder_before_minutes", sa.Integer(), nullable=False, server_default="60"),
    )
    op.add_column(
        "schedule_settings",
        sa.Column("reminder_late_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_check_constraint(
        "ck_schedule_settings_reminder_before",
        "schedule_settings",
        "reminder_before_minutes BETWEEN 10 AND 240",
    )


def downgrade() -> None:
    op.drop_constraint("ck_schedule_settings_reminder_before", "schedule_settings", type_="check")
    op.drop_column("schedule_settings", "reminder_late_enabled")
    op.drop_column("schedule_settings", "reminder_before_minutes")
    op.drop_column("schedule_settings", "reminder_before_enabled")
    op.drop_column("schedule_settings", "reminder_morning_time")
    op.drop_column("schedule_settings", "reminder_morning_enabled")
    op.drop_column("schedule_settings", "reminder_evening_time")
    op.drop_column("schedule_settings", "reminder_evening_enabled")
