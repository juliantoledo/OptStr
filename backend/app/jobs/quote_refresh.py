"""Periodic quote refresh — updates market_snapshots for all open-position symbols."""
import logging

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.position import OptionPosition, PositionStatus
from app.models.snapshot import MarketSnapshot, SnapshotKind
from app.services.market.provider import MarketDataProvider

logger = logging.getLogger(__name__)


async def refresh_open_symbols(
    db: AsyncSession,
    provider: MarketDataProvider,
) -> int:
    """Fetch fresh quotes for every distinct symbol with an OPEN position.

    Returns the number of symbols successfully refreshed.
    Failures are logged and skipped so one bad symbol doesn't abort the run.
    """
    result = await db.execute(
        select(OptionPosition.symbol)
        .where(OptionPosition.status == PositionStatus.OPEN)
        .distinct()
    )
    symbols = [row[0] for row in result]

    refreshed = 0
    for sym in symbols:
        try:
            # Remove stale snapshot so _get_or_fetch triggers a live yfinance call
            await db.execute(
                delete(MarketSnapshot).where(
                    MarketSnapshot.symbol == sym,
                    MarketSnapshot.kind == SnapshotKind.QUOTE,
                )
            )
            await db.commit()
            await provider.get_quote(sym)
            refreshed += 1
            logger.debug("Refreshed quote for %s", sym)
        except Exception:
            logger.warning("Quote refresh failed for %s", sym, exc_info=True)

    return refreshed
