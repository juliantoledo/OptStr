from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Stock(Base):
    __tablename__ = "stocks"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    symbol: Mapped[str] = mapped_column(String(20))
    shares_owned: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("0"))
    avg_cost_basis: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    cash_reserved_for_puts: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="stocks")  # noqa: F821
    option_positions: Mapped[list["OptionPosition"]] = relationship(  # noqa: F821
        "OptionPosition", back_populates="stock"
    )
