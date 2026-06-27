import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, Enum, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Strategy(str, enum.Enum):
    COVERED_CALL = "COVERED_CALL"
    CASH_SECURED_PUT = "CASH_SECURED_PUT"


class PositionStatus(str, enum.Enum):
    OPEN = "OPEN"
    CLOSED_EXPIRED = "CLOSED_EXPIRED"
    CLOSED_BOUGHT_BACK = "CLOSED_BOUGHT_BACK"
    ASSIGNED = "ASSIGNED"
    ROLLED = "ROLLED"
    NEEDS_REVIEW = "NEEDS_REVIEW"  # past expiry, awaiting outcome confirmation


class OptionPosition(Base):
    __tablename__ = "option_positions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    stock_id: Mapped[int | None] = mapped_column(ForeignKey("stocks.id"))
    strategy: Mapped[Strategy] = mapped_column(Enum(Strategy, name="strategy_enum"))
    status: Mapped[PositionStatus] = mapped_column(
        Enum(PositionStatus, name="position_status_enum"),
        default=PositionStatus.OPEN,
    )
    symbol: Mapped[str] = mapped_column(String(20))
    contracts: Mapped[int] = mapped_column(Integer)
    strike: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    expiration: Mapped[date] = mapped_column(Date)
    open_date: Mapped[date] = mapped_column(Date)
    premium_received: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    fees: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    close_date: Mapped[date | None] = mapped_column(Date)
    close_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    assigned: Mapped[bool] = mapped_column(Boolean, default=False)
    rolled_to_id: Mapped[int | None] = mapped_column(ForeignKey("option_positions.id"))
    notes: Mapped[str | None] = mapped_column(Text)

    user: Mapped["User"] = relationship("User", back_populates="option_positions")  # noqa: F821
    stock: Mapped["Stock | None"] = relationship("Stock", back_populates="option_positions")  # noqa: F821
    ledger_entries: Mapped[list["LedgerEntry"]] = relationship(  # noqa: F821
        "LedgerEntry", back_populates="position"
    )
    # Self-referential many-to-one: original (with FK rolled_to_id) → new leg (PK id).
    # remote_side tells SQLAlchemy that `id` is on the target side so selectin
    # queries WHERE id IN (rolled_to_id values), not the reverse.
    rolled_to: Mapped["OptionPosition | None"] = relationship(
        "OptionPosition",
        foreign_keys="[OptionPosition.rolled_to_id]",
        remote_side="OptionPosition.id",
        uselist=False,
    )
