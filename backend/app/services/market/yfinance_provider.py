import asyncio
import math
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

import yfinance as yf
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.snapshot import MarketSnapshot, SnapshotKind
from app.services.market.types import Candle, OptionChain, OptionContract, Quote


class SymbolNotFoundError(ValueError):
    pass


# ── payload helpers ───────────────────────────────────────────────────────────


def _f(val: Any) -> float | None:
    """Convert a value (including numpy scalars) to float, returning None for NaN/None."""
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(f) or math.isinf(f)) else f


def _i(val: Any) -> int | None:
    f = _f(val)
    return None if f is None else int(f)


def _d(val: Any) -> Decimal | None:
    f = _f(val)
    return None if f is None else Decimal(str(f))


# ── provider ──────────────────────────────────────────────────────────────────


class YFinanceProvider:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── cache helpers ─────────────────────────────────────────────────────────

    async def _get_cached(self, cache_key: str, kind: SnapshotKind) -> dict | None:
        ttl_secs = settings.market_data_ttl_seconds
        cutoff = datetime.now(timezone.utc).timestamp() - ttl_secs
        result = await self._db.execute(
            select(MarketSnapshot)
            .where(
                MarketSnapshot.symbol == cache_key,
                MarketSnapshot.kind == kind,
                MarketSnapshot.fetched_at
                >= datetime.fromtimestamp(cutoff, tz=timezone.utc),
            )
            .order_by(MarketSnapshot.fetched_at.desc())
            .limit(1)
        )
        snap = result.scalar_one_or_none()
        return snap.payload if snap else None

    async def _store(self, cache_key: str, kind: SnapshotKind, payload: dict) -> None:
        await self._db.execute(
            delete(MarketSnapshot).where(
                MarketSnapshot.symbol == cache_key,
                MarketSnapshot.kind == kind,
            )
        )
        self._db.add(MarketSnapshot(symbol=cache_key, kind=kind, payload=payload))
        await self._db.commit()

    async def _get_or_fetch(
        self, cache_key: str, kind: SnapshotKind, sync_fn
    ) -> dict:
        cached = await self._get_cached(cache_key, kind)
        if cached is not None:
            return cached
        payload = await asyncio.to_thread(sync_fn)
        await self._store(cache_key, kind, payload)
        return payload

    # ── quote ─────────────────────────────────────────────────────────────────

    def _fetch_quote_sync(self, symbol: str) -> dict:
        ticker = yf.Ticker(symbol)
        info = ticker.fast_info
        price = _f(info.last_price)
        if price is None:
            raise SymbolNotFoundError(f"No price data for {symbol!r}")
        return {
            "symbol": symbol,
            "price": price,
            "bid": None,
            "ask": None,
            "volume": _i(info.volume),
            "open": _f(info.open),
            "high": _f(info.day_high),
            "low": _f(info.day_low),
            "prev_close": _f(info.previous_close),
            "market_cap": _i(info.market_cap),
            "delayed": True,
        }

    async def get_quote(self, symbol: str) -> Quote:
        sym = symbol.upper()
        payload = await self._get_or_fetch(
            sym, SnapshotKind.QUOTE, lambda: self._fetch_quote_sync(sym)
        )
        return Quote(
            symbol=payload["symbol"],
            price=Decimal(str(payload["price"])),
            bid=_d(payload.get("bid")),
            ask=_d(payload.get("ask")),
            volume=_i(payload.get("volume")),
            open=_d(payload.get("open")),
            high=_d(payload.get("high")),
            low=_d(payload.get("low")),
            prev_close=_d(payload.get("prev_close")),
            market_cap=_i(payload.get("market_cap")),
            delayed=payload.get("delayed", True),
        )

    # ── price history ─────────────────────────────────────────────────────────

    def _fetch_history_sync(self, symbol: str, period: str, interval: str) -> dict:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval=interval, auto_adjust=True)
        if df.empty:
            raise SymbolNotFoundError(f"No history for {symbol!r}")
        candles = []
        for ts, row in df.iterrows():
            candles.append(
                {
                    "date": ts.date().isoformat(),
                    "open": _f(row.get("Open")),
                    "high": _f(row.get("High")),
                    "low": _f(row.get("Low")),
                    "close": _f(row.get("Close")),
                    "volume": _i(row.get("Volume")) or 0,
                }
            )
        return {"symbol": symbol, "period": period, "interval": interval, "candles": candles}

    async def get_price_history(
        self, symbol: str, period: str, interval: str
    ) -> list[Candle]:
        sym = symbol.upper()
        cache_key = f"{sym}:{period}:{interval}"
        payload = await self._get_or_fetch(
            cache_key,
            SnapshotKind.HISTORY,
            lambda: self._fetch_history_sync(sym, period, interval),
        )
        return [
            Candle(
                date=date.fromisoformat(c["date"]),
                open=Decimal(str(c["open"])),
                high=Decimal(str(c["high"])),
                low=Decimal(str(c["low"])),
                close=Decimal(str(c["close"])),
                volume=int(c["volume"]),
            )
            for c in payload["candles"]
        ]

    # ── option expirations ────────────────────────────────────────────────────

    def _fetch_expirations_sync(self, symbol: str) -> dict:
        ticker = yf.Ticker(symbol)
        expirations = ticker.options
        if not expirations:
            raise SymbolNotFoundError(f"No options data for {symbol!r}")
        return {"symbol": symbol, "expirations": list(expirations)}

    async def get_option_expirations(self, symbol: str) -> list[date]:
        sym = symbol.upper()
        cache_key = f"{sym}:expirations"
        payload = await self._get_or_fetch(
            cache_key,
            SnapshotKind.OPTION,
            lambda: self._fetch_expirations_sync(sym),
        )
        return [date.fromisoformat(d) for d in payload["expirations"]]

    # ── option chain ─────────────────────────────────────────────────────────

    def _fetch_chain_sync(self, symbol: str, expiration: date) -> dict:
        ticker = yf.Ticker(symbol)
        exp_str = expiration.isoformat()
        try:
            chain = ticker.option_chain(exp_str)
        except Exception as exc:
            raise SymbolNotFoundError(
                f"No option chain for {symbol!r} exp {exp_str}"
            ) from exc

        def _contracts(df) -> list[dict]:
            rows = []
            for _, row in df.iterrows():
                rows.append(
                    {
                        "strike": _f(row.get("strike")),
                        "last_price": _f(row.get("lastPrice")),
                        "bid": _f(row.get("bid")),
                        "ask": _f(row.get("ask")),
                        "volume": _i(row.get("volume")),
                        "open_interest": _i(row.get("openInterest")),
                        "implied_volatility": _f(row.get("impliedVolatility")),
                        "delta": None,
                        "in_the_money": bool(row.get("inTheMoney", False)),
                    }
                )
            return rows

        return {
            "symbol": symbol,
            "expiration": exp_str,
            "calls": _contracts(chain.calls),
            "puts": _contracts(chain.puts),
        }

    async def get_option_chain(self, symbol: str, expiration: date) -> OptionChain:
        sym = symbol.upper()
        cache_key = f"{sym}:{expiration.isoformat()}"
        payload = await self._get_or_fetch(
            cache_key,
            SnapshotKind.OPTION,
            lambda: self._fetch_chain_sync(sym, expiration),
        )

        def _parse_contracts(raw: list[dict]) -> list[OptionContract]:
            return [
                OptionContract(
                    strike=Decimal(str(c["strike"])),
                    last_price=_d(c.get("last_price")),
                    bid=_d(c.get("bid")),
                    ask=_d(c.get("ask")),
                    volume=_i(c.get("volume")),
                    open_interest=_i(c.get("open_interest")),
                    implied_volatility=_f(c.get("implied_volatility")),
                    delta=_f(c.get("delta")),
                    in_the_money=bool(c.get("in_the_money", False)),
                )
                for c in raw
            ]

        return OptionChain(
            symbol=payload["symbol"],
            expiration=date.fromisoformat(payload["expiration"]),
            calls=_parse_contracts(payload["calls"]),
            puts=_parse_contracts(payload["puts"]),
        )
