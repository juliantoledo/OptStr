from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.db import get_db
from app.models.ledger import EntryType, LedgerEntry
from app.models.position import OptionPosition, PositionStatus, Strategy
from app.models.user import User
from app.schemas.dashboard import (
    KPIs,
    MonthlyIncome,
    PnlPoint,
    UpcomingExpirations,
    UpcomingPosition,
)
from app.services import metrics
from app.services.market.provider import MarketDataProvider, get_market_provider
from app.services.market.types import OptionContract

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

_INCOME_TYPES = {EntryType.PREMIUM_IN, EntryType.STOCK_PNL, EntryType.DIVIDEND}
_COST_TYPES = {EntryType.BUYBACK_OUT, EntryType.FEE}
_TERMINAL_STATUSES = {
    PositionStatus.CLOSED_EXPIRED,
    PositionStatus.CLOSED_BOUGHT_BACK,
    PositionStatus.ASSIGNED,
}
_PENDING_STATUSES = {PositionStatus.OPEN, PositionStatus.NEEDS_REVIEW}
# ASSIGNMENT excluded: it's a balance-sheet entry (cash → shares), not P&L.
_PNL_ENTRY_TYPES = [
    EntryType.PREMIUM_IN,
    EntryType.BUYBACK_OUT,
    EntryType.FEE,
    EntryType.STOCK_PNL,
    EntryType.DIVIDEND,
    EntryType.ADJUSTMENT,
]


def _signed_amount(entry: LedgerEntry) -> Decimal:
    if entry.entry_type in _INCOME_TYPES:
        return entry.amount
    if entry.entry_type in _COST_TYPES:
        return -entry.amount
    if entry.entry_type == EntryType.ADJUSTMENT:
        return entry.amount
    return Decimal("0")


def _option_mark(contract: OptionContract) -> Decimal | None:
    if contract.bid is not None and contract.ask is not None:
        return (contract.bid + contract.ask) / 2
    return contract.last_price


async def _unrealized_for_open(
    open_positions: list[OptionPosition],
    provider: MarketDataProvider,
) -> Decimal:
    total = Decimal("0")
    for pos in open_positions:
        try:
            chain = await provider.get_option_chain(pos.symbol, pos.expiration)
            contracts = (
                chain.calls if pos.strategy == Strategy.COVERED_CALL else chain.puts
            )
            for contract in contracts:
                if contract.strike == pos.strike:
                    mark = _option_mark(contract)
                    if mark is not None:
                        total += metrics.unrealized_pnl(pos, mark)
                    break
        except Exception:
            pass
    return total


@router.get("/kpis", response_model=KPIs)
async def get_kpis(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_market_provider),
) -> KPIs:
    today = date.today()

    entries_result = await db.execute(
        select(LedgerEntry).where(LedgerEntry.user_id == current_user.id)
    )
    entries = list(entries_result.scalars().all())

    positions_result = await db.execute(
        select(OptionPosition).where(OptionPosition.user_id == current_user.id)
    )
    positions = list(positions_result.scalars().all())

    open_positions = [p for p in positions if p.status == PositionStatus.OPEN]
    terminal_positions = [p for p in positions if p.status in _TERMINAL_STATUSES]

    by_position: dict[int, list[LedgerEntry]] = defaultdict(list)
    for entry in entries:
        if entry.position_id is not None:
            by_position[entry.position_id].append(entry)

    # Premium totals
    total_premium_mtd = Decimal("0")
    total_premium_ytd = Decimal("0")
    total_premium_all_time = Decimal("0")
    for entry in entries:
        if entry.entry_type == EntryType.PREMIUM_IN:
            total_premium_all_time += entry.amount
            if entry.occurred_on.year == today.year:
                total_premium_ytd += entry.amount
                if entry.occurred_on.month == today.month:
                    total_premium_mtd += entry.amount

    # Realized P&L across all terminal positions
    realized_pnl = Decimal("0")
    for pos in terminal_positions:
        for entry in by_position.get(pos.id, []):
            realized_pnl += _signed_amount(entry)

    # Win rate
    wins = 0
    for pos in terminal_positions:
        pos_pnl = sum(
            (_signed_amount(e) for e in by_position.get(pos.id, [])), Decimal("0")
        )
        if pos_pnl > 0:
            wins += 1
    win_rate = (
        (Decimal(wins) * 100 / Decimal(len(terminal_positions))).quantize(Decimal("0.01"))
        if terminal_positions
        else Decimal("0")
    )

    unrealized = await _unrealized_for_open(open_positions, provider)

    return KPIs(
        total_premium_mtd=total_premium_mtd,
        total_premium_ytd=total_premium_ytd,
        total_premium_all_time=total_premium_all_time,
        realized_pnl=realized_pnl,
        unrealized_pnl=unrealized,
        open_positions_count=len(open_positions),
        win_rate=win_rate,
    )


@router.get("/monthly-income", response_model=list[MonthlyIncome])
async def get_monthly_income(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MonthlyIncome]:
    entries_result = await db.execute(
        select(LedgerEntry).where(
            LedgerEntry.user_id == current_user.id,
            LedgerEntry.entry_type == EntryType.PREMIUM_IN,
        )
    )
    entries = entries_result.scalars().all()

    by_month: dict[tuple[int, int], Decimal] = defaultdict(Decimal)
    for entry in entries:
        key = (entry.occurred_on.year, entry.occurred_on.month)
        by_month[key] += entry.amount

    return [
        MonthlyIncome(year=y, month=m, total_premium=total)
        for (y, m), total in sorted(by_month.items())
    ]


@router.get("/pnl-curve", response_model=list[PnlPoint])
async def get_pnl_curve(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[PnlPoint]:
    entries_result = await db.execute(
        select(LedgerEntry)
        .where(
            LedgerEntry.user_id == current_user.id,
            LedgerEntry.entry_type.in_(_PNL_ENTRY_TYPES),
        )
        .order_by(LedgerEntry.occurred_on)
    )
    entries = entries_result.scalars().all()

    daily: dict[date, Decimal] = defaultdict(Decimal)
    for entry in entries:
        daily[entry.occurred_on] += _signed_amount(entry)

    cumulative = Decimal("0")
    curve: list[PnlPoint] = []
    for d in sorted(daily):
        cumulative += daily[d]
        curve.append(PnlPoint(date=d, cumulative_pnl=cumulative))

    return curve


@router.get("/upcoming-expirations", response_model=UpcomingExpirations)
async def get_upcoming_expirations(
    look_ahead_days: int = 30,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UpcomingExpirations:
    today = date.today()

    result = await db.execute(
        select(OptionPosition).where(
            OptionPosition.user_id == current_user.id,
            OptionPosition.status.in_(_PENDING_STATUSES),
        )
    )
    positions = result.scalars().all()

    soon: list[UpcomingPosition] = []
    later: list[UpcomingPosition] = []

    for pos in positions:
        days = metrics.dte(pos.expiration, today)
        if days < 0 or days > look_ahead_days:
            continue
        item = UpcomingPosition(
            id=pos.id,
            symbol=pos.symbol,
            strategy=pos.strategy,
            status=pos.status,
            strike=pos.strike,
            expiration=pos.expiration,
            contracts=pos.contracts,
            premium_received=pos.premium_received,
            fees=pos.fees,
            dte=days,
            needs_review=pos.status == PositionStatus.NEEDS_REVIEW,
        )
        if days <= 7:
            soon.append(item)
        else:
            later.append(item)

    soon.sort(key=lambda p: p.dte)
    later.sort(key=lambda p: p.dte)

    return UpcomingExpirations(expires_soon=soon, expires_later=later)
