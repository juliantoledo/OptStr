"""Daily expiration sweep — flags past-expiry OPEN positions as NEEDS_REVIEW."""
import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import NotificationType, UserNotification
from app.models.position import OptionPosition, PositionStatus

logger = logging.getLogger(__name__)


async def sweep_expired(
    db: AsyncSession,
    today: date | None = None,
) -> tuple[int, int]:
    """Flag OPEN positions whose expiration is strictly before *today* as NEEDS_REVIEW
    and create a UserNotification for each.

    Returns (positions_flagged, notifications_created).
    Idempotent: positions already at NEEDS_REVIEW are skipped.
    """
    if today is None:
        today = date.today()

    result = await db.execute(
        select(OptionPosition).where(
            OptionPosition.status == PositionStatus.OPEN,
            OptionPosition.expiration < today,
        )
    )
    positions = list(result.scalars().all())

    flagged = 0
    for pos in positions:
        pos.status = PositionStatus.NEEDS_REVIEW
        strategy_label = "CC" if pos.strategy.value == "COVERED_CALL" else "CSP"
        db.add(
            UserNotification(
                user_id=pos.user_id,
                notification_type=NotificationType.EXPIRY_REVIEW,
                position_id=pos.id,
                message=(
                    f"{pos.symbol} {strategy_label} ${pos.strike} "
                    f"expiry {pos.expiration} — please confirm outcome "
                    f"(expired, assigned, or bought back)"
                ),
            )
        )
        flagged += 1
        logger.info(
            "Position %d (%s %s) past expiry %s → NEEDS_REVIEW",
            pos.id, pos.symbol, strategy_label, pos.expiration,
        )

    if flagged:
        await db.commit()

    return flagged, flagged  # one notification per flagged position
