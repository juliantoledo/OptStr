"""initial schema

Revision ID: a1b2c3d4e5f0
Revises:
Create Date: 2026-06-27 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "a1b2c3d4e5f0"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Enum types ────────────────────────────────────────────────────────────
    op.execute(sa.text(
        "CREATE TYPE strategy_enum AS ENUM ('COVERED_CALL', 'CASH_SECURED_PUT')"
    ))
    op.execute(sa.text(
        "CREATE TYPE position_status_enum AS ENUM "
        "('OPEN', 'CLOSED_EXPIRED', 'CLOSED_BOUGHT_BACK', 'ASSIGNED', 'ROLLED')"
    ))
    op.execute(sa.text(
        "CREATE TYPE entry_type_enum AS ENUM "
        "('PREMIUM_IN', 'BUYBACK_OUT', 'FEE', 'ASSIGNMENT', 'DIVIDEND', 'STOCK_PNL', 'ADJUSTMENT')"
    ))
    op.execute(sa.text(
        "CREATE TYPE snapshot_kind_enum AS ENUM ('QUOTE', 'OPTION', 'HISTORY')"
    ))

    # ── users ─────────────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("google_sub", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("avatar_url", sa.String(512), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_login", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("google_sub"),
    )

    # ── stocks ────────────────────────────────────────────────────────────────
    op.create_table(
        "stocks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column(
            "shares_owned",
            sa.Numeric(18, 6),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("avg_cost_basis", sa.Numeric(18, 4), nullable=True),
        sa.Column(
            "cash_reserved_for_puts",
            sa.Numeric(18, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stocks_user_id", "stocks", ["user_id"])

    # ── option_positions ──────────────────────────────────────────────────────
    op.create_table(
        "option_positions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("stock_id", sa.Integer(), nullable=True),
        sa.Column(
            "strategy",
            postgresql.ENUM(name="strategy_enum", create_type=False),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(name="position_status_enum", create_type=False),
            nullable=False,
            server_default="OPEN",
        ),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("contracts", sa.Integer(), nullable=False),
        sa.Column("strike", sa.Numeric(18, 2), nullable=False),
        sa.Column("expiration", sa.Date(), nullable=False),
        sa.Column("open_date", sa.Date(), nullable=False),
        sa.Column("premium_received", sa.Numeric(18, 2), nullable=False),
        sa.Column(
            "fees",
            sa.Numeric(18, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("close_date", sa.Date(), nullable=True),
        sa.Column("close_cost", sa.Numeric(18, 2), nullable=True),
        sa.Column(
            "assigned",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("rolled_to_id", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["stock_id"], ["stocks.id"]),
        sa.ForeignKeyConstraint(["rolled_to_id"], ["option_positions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_option_positions_user_id", "option_positions", ["user_id"])

    # ── ledger_entries ────────────────────────────────────────────────────────
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("position_id", sa.Integer(), nullable=True),
        sa.Column(
            "entry_type",
            postgresql.ENUM(name="entry_type_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column(
            "currency",
            sa.String(3),
            nullable=False,
            server_default=sa.text("'USD'"),
        ),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("memo", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["position_id"], ["option_positions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ledger_entries_user_id", "ledger_entries", ["user_id"])

    # ── market_snapshots ──────────────────────────────────────────────────────
    op.create_table(
        "market_snapshots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column(
            "kind",
            postgresql.ENUM(name="snapshot_kind_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_market_snapshots_fetched_at", "market_snapshots", ["fetched_at"])
    op.create_index(
        "ix_market_snapshots_symbol_kind", "market_snapshots", ["symbol", "kind"]
    )


def downgrade() -> None:
    op.drop_table("market_snapshots")
    op.drop_table("ledger_entries")
    op.drop_table("option_positions")
    op.drop_table("stocks")
    op.drop_table("users")

    op.execute(sa.text("DROP TYPE IF EXISTS snapshot_kind_enum"))
    op.execute(sa.text("DROP TYPE IF EXISTS entry_type_enum"))
    op.execute(sa.text("DROP TYPE IF EXISTS position_status_enum"))
    op.execute(sa.text("DROP TYPE IF EXISTS strategy_enum"))
