"""APScheduler wiring — called from FastAPI lifespan."""
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings
from app.db import AsyncSessionLocal
from app.jobs.expiration_sweep import sweep_expired
from app.jobs.quote_refresh import refresh_open_symbols

logger = logging.getLogger(__name__)

_scheduler = AsyncIOScheduler(timezone="UTC")


async def _job_quote_refresh() -> None:
    try:
        async with AsyncSessionLocal() as db:
            from app.services.market.yfinance_provider import YFinanceProvider

            provider = YFinanceProvider(db)
            count = await refresh_open_symbols(db, provider)
            logger.info("Scheduled quote refresh: %d symbol(s) updated", count)
    except Exception:
        logger.error("Scheduled quote refresh failed", exc_info=True)


async def _job_expiration_sweep() -> None:
    try:
        async with AsyncSessionLocal() as db:
            flagged, notifs = await sweep_expired(db)
            if flagged:
                logger.info(
                    "Expiration sweep: %d position(s) → NEEDS_REVIEW, "
                    "%d notification(s) created",
                    flagged, notifs,
                )
    except Exception:
        logger.error("Expiration sweep failed", exc_info=True)


def start_scheduler() -> None:
    _scheduler.add_job(
        _job_quote_refresh,
        "interval",
        seconds=settings.quote_refresh_interval_seconds,
        id="quote_refresh",
        replace_existing=True,
    )
    _scheduler.add_job(
        _job_expiration_sweep,
        "cron",
        hour=settings.expiry_sweep_hour,
        minute=0,
        id="expiration_sweep",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(
        "Scheduler started — quote refresh every %ds, sweep at %02d:00 UTC",
        settings.quote_refresh_interval_seconds,
        settings.expiry_sweep_hour,
    )


def stop_scheduler() -> None:
    if _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
