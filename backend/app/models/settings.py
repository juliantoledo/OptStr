from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class UserSettings(Base):
    __tablename__ = "user_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    default_fee_per_contract: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("0.65"), server_default="0.65"
    )
    display_currency: Mapped[str] = mapped_column(
        String(10), default="USD", server_default="USD"
    )

    user: Mapped["User"] = relationship("User")  # noqa: F821
