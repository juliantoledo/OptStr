from datetime import date
from typing import Protocol, runtime_checkable

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.services.market.types import Candle, OptionChain, Quote


@runtime_checkable
class MarketDataProvider(Protocol):
    async def get_quote(self, symbol: str) -> Quote: ...

    async def get_price_history(
        self, symbol: str, period: str, interval: str
    ) -> list[Candle]: ...

    async def get_option_expirations(self, symbol: str) -> list[date]: ...

    async def get_option_chain(self, symbol: str, expiration: date) -> OptionChain: ...


def get_market_provider(db: AsyncSession = Depends(get_db)) -> MarketDataProvider:
    from app.services.market.yfinance_provider import YFinanceProvider

    return YFinanceProvider(db)
