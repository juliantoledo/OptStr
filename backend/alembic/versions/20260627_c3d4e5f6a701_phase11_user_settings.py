"""phase11: user_settings table

Revision ID: c3d4e5f6a701
Revises: b2c3d4e5f601
Create Date: 2026-06-27
"""
import sqlalchemy as sa

from alembic import op

revision = "c3d4e5f6a701"
down_revision = "b2c3d4e5f601"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_settings",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column(
            "default_fee_per_contract",
            sa.Numeric(10, 2),
            nullable=False,
            server_default="0.65",
        ),
        sa.Column(
            "display_currency",
            sa.String(10),
            nullable=False,
            server_default="USD",
        ),
    )


def downgrade() -> None:
    op.drop_table("user_settings")
