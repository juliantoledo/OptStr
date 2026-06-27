from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models.position import PositionStatus, Strategy


class OptionPositionCreate(BaseModel):
    stock_id: int | None = None
    strategy: Strategy
    symbol: str
    contracts: int
    strike: Decimal
    expiration: date
    open_date: date
    premium_received: Decimal
    fees: Decimal = Decimal("0")
    notes: str | None = None


class OptionPositionRead(OptionPositionCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    status: PositionStatus
    close_date: date | None = None
    close_cost: Decimal | None = None
    assigned: bool
    rolled_to_id: int | None = None


# ── lifecycle action request schemas ──────────────────────────────────────────


class BuyToCloseRequest(BaseModel):
    close_cost: Decimal
    fees: Decimal = Decimal("0")
    close_date: date


class ExpireRequest(BaseModel):
    close_date: date


class AssignRequest(BaseModel):
    close_date: date
    avg_cost_basis: Decimal | None = None


class RollRequest(BaseModel):
    close_cost: Decimal
    close_fees: Decimal = Decimal("0")
    close_date: date
    new_strike: Decimal
    new_expiration: date
    new_premium_received: Decimal
    new_fees: Decimal = Decimal("0")
    new_notes: str | None = None


class RollResponse(BaseModel):
    closed: OptionPositionRead
    new: OptionPositionRead
