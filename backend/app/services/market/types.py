from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class Quote(BaseModel):
    symbol: str
    price: Decimal
    bid: Decimal | None = None
    ask: Decimal | None = None
    volume: int | None = None
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    prev_close: Decimal | None = None
    market_cap: int | None = None
    delayed: bool = True


class Candle(BaseModel):
    date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


class OptionContract(BaseModel):
    strike: Decimal
    last_price: Decimal | None = None
    bid: Decimal | None = None
    ask: Decimal | None = None
    volume: int | None = None
    open_interest: int | None = None
    implied_volatility: float | None = None
    delta: float | None = None
    in_the_money: bool = False


class OptionChain(BaseModel):
    symbol: str
    expiration: date
    calls: list[OptionContract]
    puts: list[OptionContract]
