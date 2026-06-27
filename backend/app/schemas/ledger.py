from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models.ledger import EntryType
from app.models.position import PositionStatus, Strategy


class LedgerEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    position_id: int | None
    entry_type: EntryType
    amount: Decimal
    currency: str
    occurred_on: date
    created_at: datetime
    memo: str | None
    # Enriched from joined position
    symbol: str | None = None
    strategy: Strategy | None = None
    position_status: PositionStatus | None = None


class YearlySummary(BaseModel):
    year: int
    realized_pnl: Decimal
    premium_in: Decimal
    buybacks: Decimal
    fees: Decimal
    stock_pnl: Decimal
    dividends: Decimal
    adjustments: Decimal
