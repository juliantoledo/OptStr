"""Phase 3 market data tests — yfinance mocked, caching verified, errors handled."""
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401
from app.db import get_db
from app.main import app

# ── fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def client(db: AsyncSession):
    async def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")  # type: ignore[arg-type]


def _make_ticker(
    price: float | None = 182.50,
    volume: int = 45_000_000,
    history_df: pd.DataFrame | None = None,
    expirations: tuple = ("2026-09-19", "2026-12-19"),
    chain_calls_df: pd.DataFrame | None = None,
    chain_puts_df: pd.DataFrame | None = None,
) -> MagicMock:
    ticker = MagicMock()

    ticker.fast_info.last_price = price
    ticker.fast_info.open = 180.00
    ticker.fast_info.day_high = 184.00
    ticker.fast_info.day_low = 179.50
    ticker.fast_info.previous_close = 181.00
    ticker.fast_info.volume = volume
    ticker.fast_info.market_cap = 2_800_000_000_000

    if history_df is None:
        history_df = pd.DataFrame(
            {
                "Open": [180.0, 181.0, 182.0],
                "High": [184.0, 183.0, 185.0],
                "Low": [179.0, 180.0, 181.0],
                "Close": [183.0, 182.0, 183.5],
                "Volume": [45_000_000, 40_000_000, 42_000_000],
            },
            index=pd.to_datetime(["2026-06-23", "2026-06-24", "2026-06-25"]),
        )
    ticker.history.return_value = history_df
    ticker.options = expirations

    if chain_calls_df is None:
        chain_calls_df = pd.DataFrame(
            {
                "strike": [180.0, 185.0, 190.0],
                "lastPrice": [5.0, 2.5, 1.0],
                "bid": [4.8, 2.3, 0.9],
                "ask": [5.2, 2.7, 1.1],
                "volume": [100, 200, 150],
                "openInterest": [500, 800, 300],
                "impliedVolatility": [0.25, 0.22, 0.20],
                "inTheMoney": [True, False, False],
            }
        )
    if chain_puts_df is None:
        chain_puts_df = pd.DataFrame(
            {
                "strike": [175.0, 180.0, 185.0],
                "lastPrice": [0.8, 2.0, 4.5],
                "bid": [0.7, 1.9, 4.3],
                "ask": [0.9, 2.1, 4.7],
                "volume": [50, 120, 180],
                "openInterest": [200, 600, 900],
                "impliedVolatility": [0.18, 0.21, 0.24],
                "inTheMoney": [False, False, True],
            }
        )
    mock_chain = MagicMock()
    mock_chain.calls = chain_calls_df
    mock_chain.puts = chain_puts_df
    ticker.option_chain.return_value = mock_chain
    return ticker


# ── quote ─────────────────────────────────────────────────────────────────────


async def test_quote_returns_data(client: AsyncClient, db: AsyncSession) -> None:
    ticker = _make_ticker()
    with patch("app.services.market.yfinance_provider.yf.Ticker", return_value=ticker):
        async with client as c:
            resp = await c.get("/api/market/quote/AAPL")

    assert resp.status_code == 200
    data = resp.json()
    assert data["symbol"] == "AAPL"
    assert Decimal(data["price"]) == Decimal("182.5")
    assert data["delayed"] is True


async def test_quote_cache_hit_no_extra_yf_call(
    client: AsyncClient, db: AsyncSession
) -> None:
    call_count = 0

    def counting_ticker(symbol):
        nonlocal call_count
        call_count += 1
        return _make_ticker()

    with patch("app.services.market.yfinance_provider.yf.Ticker", side_effect=counting_ticker):
        async with client as c:
            resp1 = await c.get("/api/market/quote/MSFT")
            resp2 = await c.get("/api/market/quote/MSFT")

    assert resp1.status_code == 200
    assert resp2.status_code == 200
    assert call_count == 1, "yfinance should be called once; second response from cache"
    assert resp1.json()["price"] == resp2.json()["price"]


async def test_quote_invalid_symbol_returns_404(
    client: AsyncClient, db: AsyncSession
) -> None:
    bad_ticker = _make_ticker(price=None)
    with patch("app.services.market.yfinance_provider.yf.Ticker", return_value=bad_ticker):
        async with client as c:
            resp = await c.get("/api/market/quote/INVALID_XYZ")

    assert resp.status_code == 404


# ── history ───────────────────────────────────────────────────────────────────


async def test_history_returns_candles(client: AsyncClient, db: AsyncSession) -> None:
    ticker = _make_ticker()
    with patch("app.services.market.yfinance_provider.yf.Ticker", return_value=ticker):
        async with client as c:
            resp = await c.get("/api/market/history/AAPL?period=1mo&interval=1d")

    assert resp.status_code == 200
    candles = resp.json()
    assert len(candles) == 3
    assert candles[0]["date"] == "2026-06-23"
    assert Decimal(candles[0]["close"]) == Decimal("183.0")
    # Confirm period/interval were forwarded to yfinance
    ticker.history.assert_called_once_with(period="1mo", interval="1d", auto_adjust=True)


async def test_history_cache_hit(client: AsyncClient, db: AsyncSession) -> None:
    call_count = 0

    def counting_ticker(symbol):
        nonlocal call_count
        call_count += 1
        return _make_ticker()

    with patch("app.services.market.yfinance_provider.yf.Ticker", side_effect=counting_ticker):
        async with client as c:
            await c.get("/api/market/history/NVDA?period=1y&interval=1d")
            await c.get("/api/market/history/NVDA?period=1y&interval=1d")

    assert call_count == 1


async def test_history_different_params_separate_cache(
    client: AsyncClient, db: AsyncSession
) -> None:
    call_count = 0

    def counting_ticker(symbol):
        nonlocal call_count
        call_count += 1
        return _make_ticker()

    with patch("app.services.market.yfinance_provider.yf.Ticker", side_effect=counting_ticker):
        async with client as c:
            await c.get("/api/market/history/SPY?period=1y&interval=1d")
            await c.get("/api/market/history/SPY?period=6mo&interval=1wk")

    assert call_count == 2, "Different period/interval combos must be cached separately"


async def test_history_empty_returns_404(client: AsyncClient, db: AsyncSession) -> None:
    empty_ticker = _make_ticker(history_df=pd.DataFrame())
    with patch("app.services.market.yfinance_provider.yf.Ticker", return_value=empty_ticker):
        async with client as c:
            resp = await c.get("/api/market/history/INVALID_XYZ")

    assert resp.status_code == 404


# ── expirations ───────────────────────────────────────────────────────────────


async def test_expirations_returns_dates(client: AsyncClient, db: AsyncSession) -> None:
    ticker = _make_ticker(expirations=("2026-09-19", "2026-10-17", "2026-12-19"))
    with patch("app.services.market.yfinance_provider.yf.Ticker", return_value=ticker):
        async with client as c:
            resp = await c.get("/api/market/expirations/AAPL")

    assert resp.status_code == 200
    expirations = resp.json()
    assert expirations == ["2026-09-19", "2026-10-17", "2026-12-19"]


async def test_expirations_empty_returns_404(
    client: AsyncClient, db: AsyncSession
) -> None:
    no_options_ticker = _make_ticker(expirations=())
    with patch("app.services.market.yfinance_provider.yf.Ticker", return_value=no_options_ticker):
        async with client as c:
            resp = await c.get("/api/market/expirations/INVALID_XYZ")

    assert resp.status_code == 404


# ── option chain ──────────────────────────────────────────────────────────────


async def test_chain_returns_calls_and_puts(
    client: AsyncClient, db: AsyncSession
) -> None:
    ticker = _make_ticker()
    with patch("app.services.market.yfinance_provider.yf.Ticker", return_value=ticker):
        async with client as c:
            resp = await c.get("/api/market/chain/AAPL/2026-09-19")

    assert resp.status_code == 200
    chain = resp.json()
    assert chain["symbol"] == "AAPL"
    assert chain["expiration"] == "2026-09-19"
    assert len(chain["calls"]) == 3
    assert len(chain["puts"]) == 3
    # Spot-check a call
    call = chain["calls"][0]
    assert Decimal(call["strike"]) == Decimal("180.0")
    assert call["in_the_money"] is True
    assert call["implied_volatility"] == pytest.approx(0.25)


async def test_chain_cache_hit(client: AsyncClient, db: AsyncSession) -> None:
    call_count = 0

    def counting_ticker(symbol):
        nonlocal call_count
        call_count += 1
        return _make_ticker()

    with patch("app.services.market.yfinance_provider.yf.Ticker", side_effect=counting_ticker):
        async with client as c:
            await c.get("/api/market/chain/TSLA/2026-09-19")
            await c.get("/api/market/chain/TSLA/2026-09-19")

    assert call_count == 1


async def test_chain_different_expirations_separate_cache(
    client: AsyncClient, db: AsyncSession
) -> None:
    call_count = 0

    def counting_ticker(symbol):
        nonlocal call_count
        call_count += 1
        return _make_ticker()

    with patch("app.services.market.yfinance_provider.yf.Ticker", side_effect=counting_ticker):
        async with client as c:
            await c.get("/api/market/chain/QQQ/2026-09-19")
            await c.get("/api/market/chain/QQQ/2026-12-19")

    assert call_count == 2, "Different expirations must be cached under separate keys"


# ── trade model ────────────────────────────────────────────────────────────────


async def test_model_csp_golden_values(client: AsyncClient) -> None:
    """
    CSP: strike=150, mark=1.50/share, contracts=1, expiration=2026-09-19 (84 DTE from 2026-07-27)
    total_premium = 1.50 × 100 = 150
    capital_at_risk = 150 × 100 = 15,000
    roc = 150 / 15,000 = 0.01
    annualized_yield = 0.01 × 365/84 ≈ 0.04345...
    breakeven = 150 - 1.50 = 148.50
    """
    async with client as c:
        resp = await c.get(
            "/api/market/model",
            params={
                "symbol": "AAPL",
                "strategy": "CASH_SECURED_PUT",
                "strike": "150",
                "expiration": "2026-09-19",
                "mark_price": "1.50",
                "contracts": 1,
            },
        )
    assert resp.status_code == 200
    data = resp.json()

    assert data["symbol"] == "AAPL"
    assert data["strategy"] == "CASH_SECURED_PUT"
    assert Decimal(data["total_premium"]) == Decimal("150")
    assert Decimal(data["capital_at_risk"]) == Decimal("15000")
    assert Decimal(data["breakeven"]) == Decimal("148.50")
    # ROC = 0.01 exactly
    assert Decimal(data["return_on_capital"]) == Decimal("150") / Decimal("15000")


async def test_model_cc_with_cost_basis(client: AsyncClient) -> None:
    """
    CC: strike=190, mark=2.00/share, avg_cost_basis=175, contracts=2
    total_premium = 2.00 × 200 = 400
    capital_at_risk = 175 × 200 = 35,000
    breakeven = 175 - 2.00 = 173.00
    """
    async with client as c:
        resp = await c.get(
            "/api/market/model",
            params={
                "symbol": "AAPL",
                "strategy": "COVERED_CALL",
                "strike": "190",
                "expiration": "2026-09-19",
                "mark_price": "2.00",
                "contracts": 2,
                "avg_cost_basis": "175",
            },
        )
    assert resp.status_code == 200
    data = resp.json()

    assert Decimal(data["total_premium"]) == Decimal("400")
    assert Decimal(data["capital_at_risk"]) == Decimal("35000")
    assert Decimal(data["breakeven"]) == Decimal("173.00")


async def test_model_requires_valid_strategy(client: AsyncClient) -> None:
    async with client as c:
        resp = await c.get(
            "/api/market/model",
            params={
                "symbol": "AAPL",
                "strategy": "INVALID",
                "strike": "150",
                "expiration": "2026-09-19",
                "mark_price": "1.50",
            },
        )
    assert resp.status_code == 422
