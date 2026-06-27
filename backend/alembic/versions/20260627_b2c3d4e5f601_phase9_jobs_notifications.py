"""phase 9: add NEEDS_REVIEW status and user_notifications table

Revision ID: b2c3d4e5f601
Revises: a1b2c3d4e5f0
Create Date: 2026-06-27 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b2c3d4e5f601"
down_revision: Union[str, None] = "a1b2c3d4e5f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Extend existing enum with new status value
    op.execute(
        sa.text(
            "ALTER TYPE position_status_enum ADD VALUE IF NOT EXISTS 'NEEDS_REVIEW'"
        )
    )

    # New enum for notification categories
    op.execute(
        sa.text("CREATE TYPE notification_type_enum AS ENUM ('EXPIRY_REVIEW')")
    )

    op.create_table(
        "user_notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "notification_type",
            postgresql.ENUM(name="notification_type_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("position_id", sa.Integer(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["position_id"], ["option_positions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_notifications_user_id", "user_notifications", ["user_id"])


def downgrade() -> None:
    op.drop_table("user_notifications")
    op.execute(sa.text("DROP TYPE IF EXISTS notification_type_enum"))
    # PostgreSQL does not support removing a value from an enum type;
    # downgrading leaves NEEDS_REVIEW in position_status_enum.
