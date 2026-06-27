"""Phase 1 model tests — create, query, FK relationships, enums, roll chain."""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import LedgerEntry, MarketSnapshot, OptionPosition, Stock, User
from app.models.ledger import EntryType
from app.models.position import PositionStatus, Strategy
from app.models.snapshot import SnapshotKind

# ── helpers ──────────────────────────────────────────────────────────────────

def make_user(suffix: str = "") -> User:
    now = datetime.now(timezone.utc)
    return User(
        google_sub=f"sub_{suffix}",
        email=f"user_{suffix}@test.com",
        name=f"User {suffix}",
        created_at=now,
    )


def make_stock(user_id: int, symbol: str) -> Stock:
    return Stock(
        user_id=user_id,
        symbol=symbol,
        shares_owned=Decimal("100"),
        avg_cost_basis=Decimal("150.00"),
        cash_reserved_for_puts=Decimal("0"),
    )


def make_position(user_id: int, stock_id: int, strategy: Strategy) -> OptionPosition:
    return OptionPosition(
        user_id=user_id,
        stock_id=stock_id,
        strategy=strategy,
        status=PositionStatus.OPEN,
        symbol="AAPL",
        contracts=1,
        strike=Decimal("185.00"),
        expiration=date(2026, 8, 15),
        open_date=date(2026, 6, 27),
        premium_received=Decimal("180.00"),
        fees=Decimal("1.30"),
    )


# ── User ─────────────────────────────────────────────────────────────────────

async def test_create_and_query_user(db: AsyncSession) -> None:
    user = make_user("u1")
    db.add(user)
    await db.commit()

    result = await db.execute(select(User).where(User.google_sub == "sub_u1"))
    fetched = result.scalar_one()

    assert fetched.email == "user_u1@test.com"
    assert fetched.last_login is None
    assert fetched.id is not None


async def test_user_google_sub_unique(db: AsyncSession) -> None:
    db.add(make_user("uq"))
    await db.commit()

    db.add(make_user("uq"))
    with pytest.raises(Exception):  # IntegrityError
        await db.commit()
    await db.rollback()


# ── Stock ─────────────────────────────────────────────────────────────────────

async def test_create_and_query_stock(db: AsyncSession) -> None:
    user = make_user("s1")
    db.add(user)
    await db.flush()

    stock = make_stock(user.id, "MSFT")
    db.add(stock)
    await db.commit()

    result = await db.execute(select(Stock).where(Stock.symbol == "MSFT"))
    fetched = result.scalar_one()

    assert fetched.shares_owned == Decimal("100")
    assert fetched.avg_cost_basis == Decimal("150.00")
    assert fetched.user_id == user.id


async def test_stock_user_relationship(db: AsyncSession) -> None:
    user = make_user("s2")
    db.add(user)
    await db.flush()
    db.add(make_stock(user.id, "NVDA"))
    await db.commit()

    result = await db.execute(
        select(User).where(User.google_sub == "sub_s2").options(selectinload(User.stocks))
    )
    fetched_user = result.scalar_one()
    assert len(fetched_user.stocks) == 1
    assert fetched_user.stocks[0].symbol == "NVDA"


# ── OptionPosition ────────────────────────────────────────────────────────────

async def test_covered_call_enum(db: AsyncSession) -> None:
    user = make_user("p1")
    db.add(user)
    await db.flush()
    stock = make_stock(user.id, "AAPL")
    db.add(stock)
    await db.flush()

    pos = make_position(user.id, stock.id, Strategy.COVERED_CALL)
    db.add(pos)
    await db.commit()

    result = await db.execute(select(OptionPosition).where(OptionPosition.user_id == user.id))
    fetched = result.scalar_one()

    assert fetched.strategy == Strategy.COVERED_CALL
    assert fetched.status == PositionStatus.OPEN
    assert fetched.strike == Decimal("185.00")
    assert fetched.premium_received == Decimal("180.00")
    assert fetched.assigned is False


async def test_cash_secured_put_enum(db: AsyncSession) -> None:
    user = make_user("p2")
    db.add(user)
    await db.flush()
    stock = make_stock(user.id, "TSLA")
    db.add(stock)
    await db.flush()

    pos = make_position(user.id, stock.id, Strategy.CASH_SECURED_PUT)
    db.add(pos)
    await db.commit()

    result = await db.execute(select(OptionPosition).where(OptionPosition.user_id == user.id))
    fetched = result.scalar_one()
    assert fetched.strategy == Strategy.CASH_SECURED_PUT


async def test_all_position_statuses(db: AsyncSession) -> None:
    user = make_user("p3")
    db.add(user)
    await db.flush()

    for status in PositionStatus:
        pos = OptionPosition(
            user_id=user.id,
            strategy=Strategy.COVERED_CALL,
            status=status,
            symbol="SPY",
            contracts=1,
            strike=Decimal("500.00"),
            expiration=date(2026, 9, 19),
            open_date=date(2026, 6, 27),
            premium_received=Decimal("50.00"),
            fees=Decimal("0"),
        )
        db.add(pos)
    await db.commit()

    result = await db.execute(
        select(OptionPosition).where(OptionPosition.user_id == user.id)
    )
    rows = result.scalars().all()
    assert {r.status for r in rows} == set(PositionStatus)


async def test_position_nullable_stock_id(db: AsyncSession) -> None:
    """A CSP can exist without a stock entry (pure put on non-held symbol)."""
    user = make_user("p4")
    db.add(user)
    await db.flush()

    pos = OptionPosition(
        user_id=user.id,
        stock_id=None,
        strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.OPEN,
        symbol="QQQ",
        contracts=1,
        strike=Decimal("450.00"),
        expiration=date(2026, 9, 19),
        open_date=date(2026, 6, 27),
        premium_received=Decimal("200.00"),
        fees=Decimal("1.30"),
    )
    db.add(pos)
    await db.commit()

    result = await db.execute(
        select(OptionPosition).where(
            OptionPosition.symbol == "QQQ",
            OptionPosition.user_id == user.id,
        )
    )
    fetched = result.scalar_one()
    assert fetched.stock_id is None


# ── Roll chain (rolled_to_id self-reference) ──────────────────────────────────

async def test_rolled_to_id_self_reference(db: AsyncSession) -> None:
    user = make_user("roll1")
    db.add(user)
    await db.flush()

    # Original position
    original = OptionPosition(
        user_id=user.id,
        strategy=Strategy.COVERED_CALL,
        status=PositionStatus.ROLLED,
        symbol="AAPL",
        contracts=1,
        strike=Decimal("180.00"),
        expiration=date(2026, 7, 18),
        open_date=date(2026, 6, 1),
        premium_received=Decimal("150.00"),
        fees=Decimal("1.30"),
    )
    db.add(original)
    await db.flush()

    # New leg after roll
    new_leg = OptionPosition(
        user_id=user.id,
        strategy=Strategy.COVERED_CALL,
        status=PositionStatus.OPEN,
        symbol="AAPL",
        contracts=1,
        strike=Decimal("185.00"),
        expiration=date(2026, 8, 15),
        open_date=date(2026, 7, 5),
        premium_received=Decimal("200.00"),
        fees=Decimal("1.30"),
    )
    db.add(new_leg)
    await db.flush()

    original.rolled_to_id = new_leg.id
    await db.commit()
    # Clear identity map so the next query loads fresh objects from the DB
    # (expire_on_commit=False keeps rolled_to=None cached otherwise).
    db.expunge_all()

    result = await db.execute(
        select(OptionPosition)
        .where(OptionPosition.id == original.id)
        .options(selectinload(OptionPosition.rolled_to))
    )
    fetched = result.scalar_one()

    assert fetched.rolled_to_id == new_leg.id
    assert fetched.rolled_to is not None
    assert fetched.rolled_to.id == new_leg.id
    assert fetched.rolled_to.strike == Decimal("185.00")
    assert fetched.status == PositionStatus.ROLLED


# ── LedgerEntry ───────────────────────────────────────────────────────────────

async def test_all_entry_types(db: AsyncSession) -> None:
    user = make_user("le1")
    db.add(user)
    await db.flush()

    for et in EntryType:
        db.add(LedgerEntry(
            user_id=user.id,
            entry_type=et,
            amount=Decimal("100.00"),
            currency="USD",
            occurred_on=date(2026, 6, 27),
        ))
    await db.commit()

    result = await db.execute(
        select(LedgerEntry).where(LedgerEntry.user_id == user.id)
    )
    rows = result.scalars().all()
    assert {r.entry_type for r in rows} == set(EntryType)


async def test_ledger_links_to_position(db: AsyncSession) -> None:
    user = make_user("le2")
    db.add(user)
    await db.flush()

    pos = OptionPosition(
        user_id=user.id,
        strategy=Strategy.COVERED_CALL,
        status=PositionStatus.OPEN,
        symbol="AAPL",
        contracts=1,
        strike=Decimal("185.00"),
        expiration=date(2026, 8, 15),
        open_date=date(2026, 6, 27),
        premium_received=Decimal("180.00"),
        fees=Decimal("0"),
    )
    db.add(pos)
    await db.flush()

    entry = LedgerEntry(
        user_id=user.id,
        position_id=pos.id,
        entry_type=EntryType.PREMIUM_IN,
        amount=Decimal("180.00"),
        currency="USD",
        occurred_on=date(2026, 6, 27),
        memo="AAPL CC open",
    )
    db.add(entry)
    await db.commit()

    result = await db.execute(
        select(LedgerEntry)
        .where(LedgerEntry.user_id == user.id)
        .options(selectinload(LedgerEntry.position))
    )
    fetched = result.scalar_one()

    assert fetched.amount == Decimal("180.00")
    assert fetched.position is not None
    assert fetched.position.id == pos.id
    assert fetched.entry_type == EntryType.PREMIUM_IN


async def test_ledger_nullable_position(db: AsyncSession) -> None:
    user = make_user("le3")
    db.add(user)
    await db.flush()

    entry = LedgerEntry(
        user_id=user.id,
        position_id=None,
        entry_type=EntryType.DIVIDEND,
        amount=Decimal("50.00"),
        currency="USD",
        occurred_on=date(2026, 6, 15),
        memo="AAPL dividend",
    )
    db.add(entry)
    await db.commit()

    result = await db.execute(
        select(LedgerEntry).where(
            LedgerEntry.entry_type == EntryType.DIVIDEND,
            LedgerEntry.user_id == user.id,
        )
    )
    fetched = result.scalar_one()
    assert fetched.position_id is None


# ── MarketSnapshot ────────────────────────────────────────────────────────────

async def test_market_snapshot_jsonb(db: AsyncSession) -> None:
    # Use a symbol reserved for model tests to avoid collisions with market tests
    payload = {"price": 182.50, "bid": 182.45, "ask": 182.55, "volume": 45_000_000}
    snap = MarketSnapshot(symbol="MODEL_AAPL", kind=SnapshotKind.QUOTE, payload=payload)
    db.add(snap)
    await db.commit()

    result = await db.execute(
        select(MarketSnapshot).where(MarketSnapshot.symbol == "MODEL_AAPL")
    )
    fetched = result.scalar_one()

    assert fetched.kind == SnapshotKind.QUOTE
    assert fetched.payload["price"] == 182.50
    assert fetched.fetched_at is not None


async def test_all_snapshot_kinds(db: AsyncSession) -> None:
    for kind in SnapshotKind:
        db.add(MarketSnapshot(symbol="MODEL_SPY", kind=kind, payload={"kind": kind.value}))
    await db.commit()

    result = await db.execute(select(MarketSnapshot).where(MarketSnapshot.symbol == "MODEL_SPY"))
    rows = result.scalars().all()
    assert {r.kind for r in rows} == set(SnapshotKind)


# ── Money is always Decimal, never float ─────────────────────────────────────

async def test_money_returns_decimal(db: AsyncSession) -> None:
    user = make_user("dec1")
    db.add(user)
    await db.flush()
    stock = make_stock(user.id, "AMZN")
    db.add(stock)
    await db.commit()

    result = await db.execute(select(Stock).where(Stock.symbol == "AMZN"))
    fetched = result.scalar_one()

    assert isinstance(fetched.shares_owned, Decimal)
    assert isinstance(fetched.avg_cost_basis, Decimal)
