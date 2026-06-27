import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class EntryType(str, enum.Enum):
    PREMIUM_IN = "PREMIUM_IN"
    BUYBACK_OUT = "BUYBACK_OUT"
    FEE = "FEE"
    ASSIGNMENT = "ASSIGNMENT"
    DIVIDEND = "DIVIDEND"
    STOCK_PNL = "STOCK_PNL"
    ADJUSTMENT = "ADJUSTMENT"


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    position_id: Mapped[int | None] = mapped_column(ForeignKey("option_positions.id"))
    entry_type: Mapped[EntryType] = mapped_column(Enum(EntryType, name="entry_type_enum"))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    occurred_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    memo: Mapped[str | None] = mapped_column(Text)

    user: Mapped["User"] = relationship("User", back_populates="ledger_entries")  # noqa: F821
    position: Mapped["OptionPosition | None"] = relationship(  # noqa: F821
        "OptionPosition", back_populates="ledger_entries"
    )
