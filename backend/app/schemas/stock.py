from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class StockCreate(BaseModel):
    symbol: str
    shares_owned: Decimal = Decimal("0")
    avg_cost_basis: Decimal | None = None
    cash_reserved_for_puts: Decimal = Decimal("0")
    notes: str | None = None


class StockUpdate(BaseModel):
    symbol: str | None = None
    shares_owned: Decimal | None = None
    avg_cost_basis: Decimal | None = None
    cash_reserved_for_puts: Decimal | None = None
    notes: str | None = None


class StockRead(StockCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    created_at: datetime
