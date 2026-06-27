from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.models.position import Strategy


class TradeModel(BaseModel):
    symbol: str
    strategy: Strategy
    strike: Decimal
    expiration: date
    contracts: int
    dte: int
    mark_price: Decimal
    total_premium: Decimal
    capital_at_risk: Decimal
    return_on_capital: Decimal
    annualized_yield: Decimal
    breakeven: Decimal
