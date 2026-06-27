from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query

from app.models.position import Strategy
from app.schemas.market import TradeModel
from app.services import metrics
from app.services.market.provider import MarketDataProvider, get_market_provider
from app.services.market.types import Candle, OptionChain, Quote
from app.services.market.yfinance_provider import SymbolNotFoundError

router = APIRouter(prefix="/api/market", tags=["market"])


def _not_found(exc: SymbolNotFoundError) -> Exception:
    from fastapi import HTTPException
    return HTTPException(status_code=404, detail=str(exc))


@router.get("/quote/{symbol}", response_model=Quote)
async def get_quote(
    symbol: str,
    provider: MarketDataProvider = Depends(get_market_provider),
) -> Quote:
    try:
        return await provider.get_quote(symbol)
    except SymbolNotFoundError as e:
        raise _not_found(e)


@router.get("/history/{symbol}", response_model=list[Candle])
async def get_history(
    symbol: str,
    period: str = "1y",
    interval: str = "1d",
    provider: MarketDataProvider = Depends(get_market_provider),
) -> list[Candle]:
    try:
        return await provider.get_price_history(symbol, period, interval)
    except SymbolNotFoundError as e:
        raise _not_found(e)


@router.get("/expirations/{symbol}", response_model=list[date])
async def get_expirations(
    symbol: str,
    provider: MarketDataProvider = Depends(get_market_provider),
) -> list[date]:
    try:
        return await provider.get_option_expirations(symbol)
    except SymbolNotFoundError as e:
        raise _not_found(e)


@router.get("/chain/{symbol}/{expiration}", response_model=OptionChain)
async def get_option_chain(
    symbol: str,
    expiration: date,
    provider: MarketDataProvider = Depends(get_market_provider),
) -> OptionChain:
    try:
        return await provider.get_option_chain(symbol, expiration)
    except SymbolNotFoundError as e:
        raise _not_found(e)


@router.get("/model", response_model=TradeModel)
async def model_trade(
    symbol: str,
    strategy: Strategy,
    strike: Decimal,
    expiration: date,
    mark_price: Decimal,
    contracts: int = Query(default=1, ge=1),
    avg_cost_basis: Decimal | None = None,
) -> TradeModel:
    """
    Compute prospective CC/CSP trade metrics without writing anything to the DB.
    mark_price is the per-share option premium (e.g., mid of bid/ask).
    """
    from types import SimpleNamespace

    today = date.today()
    d = metrics.dte(expiration, today)
    total = mark_price * 100 * contracts

    pos = SimpleNamespace(
        strategy=strategy,
        contracts=contracts,
        strike=strike,
        expiration=expiration,
        open_date=today,
        close_date=None,
        premium_received=total,
        fees=Decimal("0"),
        close_cost=None,
    )

    capital = metrics.capital_at_risk(pos, avg_cost_basis)  # type: ignore[arg-type]
    net = metrics.net_premium(pos)  # type: ignore[arg-type]
    roc = metrics.return_on_capital(net, capital)
    yld = metrics.annualized_yield(roc, max(d, 1))

    if strategy == Strategy.COVERED_CALL:
        breakeven = (avg_cost_basis if avg_cost_basis is not None else strike) - mark_price
    else:
        breakeven = strike - mark_price

    return TradeModel(
        symbol=symbol.upper(),
        strategy=strategy,
        strike=strike,
        expiration=expiration,
        contracts=contracts,
        dte=d,
        mark_price=mark_price,
        total_premium=total,
        capital_at_risk=capital,
        return_on_capital=roc,
        annualized_yield=yld,
        breakeven=breakeven,
    )
