from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.models.position import PositionStatus, Strategy


class KPIs(BaseModel):
    total_premium_mtd: Decimal
    total_premium_ytd: Decimal
    total_premium_all_time: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    open_positions_count: int
    win_rate: Decimal  # 0–100


class MonthlyIncome(BaseModel):
    year: int
    month: int
    total_premium: Decimal


class PnlPoint(BaseModel):
    date: date
    cumulative_pnl: Decimal


class UpcomingPosition(BaseModel):
    id: int
    symbol: str
    strategy: Strategy
    status: PositionStatus
    strike: Decimal
    expiration: date
    contracts: int
    premium_received: Decimal
    fees: Decimal
    dte: int
    needs_review: bool


class UpcomingExpirations(BaseModel):
    expires_soon: list[UpcomingPosition]   # DTE 0–7
    expires_later: list[UpcomingPosition]  # DTE 8–look_ahead_days
