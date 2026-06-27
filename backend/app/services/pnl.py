"""
Lifecycle actions for option positions.

Each action mutates the position's status and writes the correct immutable
ledger_entries.  All money is in USD; amounts are totals (not per-share).
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ledger import EntryType, LedgerEntry
from app.models.position import OptionPosition, PositionStatus, Strategy
from app.schemas.position import OptionPositionCreate

# Statuses that can be acted upon by lifecycle transitions.
# NEEDS_REVIEW is set by the sweep when a position passes expiry without
# an explicit outcome; users confirm the outcome via the same API endpoints.
_ACTIONABLE = {PositionStatus.OPEN, PositionStatus.NEEDS_REVIEW}

# ── helpers ────────────────────────────────────────────────────────────────────


def _fee(user_id: int, position_id: int, amount: Decimal, on: date, memo: str) -> LedgerEntry:
    return LedgerEntry(
        user_id=user_id,
        position_id=position_id,
        entry_type=EntryType.FEE,
        amount=amount,
        currency="USD",
        occurred_on=on,
        memo=memo,
    )


# ── open ───────────────────────────────────────────────────────────────────────


async def open_position(
    db: AsyncSession,
    user_id: int,
    data: OptionPositionCreate,
) -> OptionPosition:
    position = OptionPosition(
        user_id=user_id,
        stock_id=data.stock_id,
        strategy=data.strategy,
        status=PositionStatus.OPEN,
        symbol=data.symbol.upper(),
        contracts=data.contracts,
        strike=data.strike,
        expiration=data.expiration,
        open_date=data.open_date,
        premium_received=data.premium_received,
        fees=data.fees,
        notes=data.notes,
    )
    db.add(position)
    await db.flush()

    db.add(
        LedgerEntry(
            user_id=user_id,
            position_id=position.id,
            entry_type=EntryType.PREMIUM_IN,
            amount=data.premium_received,
            currency="USD",
            occurred_on=data.open_date,
            memo=f"{position.symbol} {data.strategy.value} open",
        )
    )
    if data.fees > 0:
        db.add(_fee(
            user_id, position.id, data.fees, data.open_date,
            f"{position.symbol} open fees",
        ))

    await db.commit()
    await db.refresh(position)
    return position


# ── buy to close ───────────────────────────────────────────────────────────────


async def buy_to_close(
    db: AsyncSession,
    position: OptionPosition,
    close_cost: Decimal,
    fees: Decimal,
    close_date: date,
) -> OptionPosition:
    if position.status not in _ACTIONABLE:
        raise ValueError(
            f"Position {position.id} cannot be closed (status={position.status.value})"
        )

    position.status = PositionStatus.CLOSED_BOUGHT_BACK
    position.close_date = close_date
    position.close_cost = close_cost

    db.add(
        LedgerEntry(
            user_id=position.user_id,
            position_id=position.id,
            entry_type=EntryType.BUYBACK_OUT,
            amount=close_cost,
            currency="USD",
            occurred_on=close_date,
            memo=f"{position.symbol} buy to close",
        )
    )
    if fees > 0:
        db.add(_fee(
            position.user_id, position.id, fees, close_date,
            f"{position.symbol} close fees",
        ))

    await db.commit()
    await db.refresh(position)
    return position


# ── expire ─────────────────────────────────────────────────────────────────────


async def mark_expired(
    db: AsyncSession,
    position: OptionPosition,
    close_date: date,
) -> OptionPosition:
    if position.status not in _ACTIONABLE:
        raise ValueError(
            f"Position {position.id} cannot be expired"
            f" (status={position.status.value})"
        )

    position.status = PositionStatus.CLOSED_EXPIRED
    position.close_date = close_date
    # Premium was already booked at open — no new ledger entries needed.

    await db.commit()
    await db.refresh(position)
    return position


# ── assign ─────────────────────────────────────────────────────────────────────


async def mark_assigned(
    db: AsyncSession,
    position: OptionPosition,
    close_date: date,
    avg_cost_basis: Decimal | None = None,
) -> OptionPosition:
    if position.status not in _ACTIONABLE:
        raise ValueError(
            f"Position {position.id} cannot be assigned"
            f" (status={position.status.value})"
        )

    position.status = PositionStatus.ASSIGNED
    position.close_date = close_date
    position.assigned = True

    if position.strategy == Strategy.COVERED_CALL:
        if avg_cost_basis is None:
            raise ValueError("avg_cost_basis is required to compute STOCK_PNL for a CC assignment")
        shares_called = 100 * position.contracts
        stock_pnl = (position.strike - avg_cost_basis) * shares_called
        db.add(
            LedgerEntry(
                user_id=position.user_id,
                position_id=position.id,
                entry_type=EntryType.STOCK_PNL,
                amount=stock_pnl,
                currency="USD",
                occurred_on=close_date,
                memo=(
                    f"{position.symbol} CC assigned: {shares_called} shares"
                    f" called at {position.strike}"
                ),
            )
        )
    else:  # CASH_SECURED_PUT
        cash_deployed = position.strike * 100 * position.contracts
        db.add(
            LedgerEntry(
                user_id=position.user_id,
                position_id=position.id,
                entry_type=EntryType.ASSIGNMENT,
                amount=cash_deployed,
                currency="USD",
                occurred_on=close_date,
                memo=(
                    f"{position.symbol} CSP assigned: {100 * position.contracts} shares"
                    f" at {position.strike}"
                ),
            )
        )

    await db.commit()
    await db.refresh(position)
    return position


# ── roll ───────────────────────────────────────────────────────────────────────


async def roll(
    db: AsyncSession,
    position: OptionPosition,
    close_cost: Decimal,
    close_fees: Decimal,
    close_date: date,
    new_strike: Decimal,
    new_expiration: date,
    new_premium_received: Decimal,
    new_fees: Decimal,
    new_notes: str | None = None,
) -> tuple[OptionPosition, OptionPosition]:
    if position.status not in _ACTIONABLE:
        raise ValueError(
            f"Position {position.id} cannot be rolled"
            f" (status={position.status.value})"
        )

    # Close old leg
    position.status = PositionStatus.ROLLED
    position.close_date = close_date
    position.close_cost = close_cost

    db.add(
        LedgerEntry(
            user_id=position.user_id,
            position_id=position.id,
            entry_type=EntryType.BUYBACK_OUT,
            amount=close_cost,
            currency="USD",
            occurred_on=close_date,
            memo=f"{position.symbol} roll: close leg",
        )
    )
    if close_fees > 0:
        db.add(_fee(
            position.user_id, position.id, close_fees, close_date,
            f"{position.symbol} roll close fees",
        ))

    # Open new leg
    new_leg = OptionPosition(
        user_id=position.user_id,
        stock_id=position.stock_id,
        strategy=position.strategy,
        status=PositionStatus.OPEN,
        symbol=position.symbol,
        contracts=position.contracts,
        strike=new_strike,
        expiration=new_expiration,
        open_date=close_date,
        premium_received=new_premium_received,
        fees=new_fees,
        notes=new_notes,
    )
    db.add(new_leg)
    await db.flush()

    position.rolled_to_id = new_leg.id

    db.add(
        LedgerEntry(
            user_id=position.user_id,
            position_id=new_leg.id,
            entry_type=EntryType.PREMIUM_IN,
            amount=new_premium_received,
            currency="USD",
            occurred_on=close_date,
            memo=f"{position.symbol} roll: new leg",
        )
    )
    if new_fees > 0:
        db.add(_fee(
            position.user_id, new_leg.id, new_fees, close_date,
            f"{position.symbol} roll open fees",
        ))

    await db.commit()
    await db.refresh(position)
    await db.refresh(new_leg)
    return position, new_leg


# ── realized P&L ───────────────────────────────────────────────────────────────

_INCOME_TYPES = {EntryType.PREMIUM_IN, EntryType.STOCK_PNL, EntryType.DIVIDEND}
_COST_TYPES = {EntryType.BUYBACK_OUT, EntryType.FEE}
# ASSIGNMENT is balance-sheet (cash → shares), not P&L.
# ADJUSTMENT can be +/-.


async def realized_pnl(db: AsyncSession, position_id: int) -> Decimal:
    """Sum the ledger entries for a single position to compute realized P&L."""
    result = await db.execute(
        select(LedgerEntry).where(LedgerEntry.position_id == position_id)
    )
    pnl = Decimal("0")
    for entry in result.scalars().all():
        if entry.entry_type in _INCOME_TYPES:
            pnl += entry.amount
        elif entry.entry_type in _COST_TYPES:
            pnl -= entry.amount
        elif entry.entry_type == EntryType.ADJUSTMENT:
            pnl += entry.amount
    return pnl
