"""
Phase 4 lifecycle + P&L tests.

Every test that touches a lifecycle action has hand-calculated expected values
in a comment block above the assertions.  The ledger is immutable — tests only
read entries, never modify them after the lifecycle call.
"""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401
from app.auth.jwt_utils import create_access_token
from app.db import get_db
from app.main import app
from app.models import LedgerEntry, User
from app.models.ledger import EntryType
from app.models.position import PositionStatus, Strategy
from app.schemas.position import OptionPositionCreate
from app.services import pnl

# ── fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def client(db: AsyncSession):
    async def _override():
        yield db

    app.dependency_overrides[get_db] = _override
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")  # type: ignore[arg-type]


async def _make_user(db: AsyncSession, suffix: str) -> User:
    user = User(
        google_sub=f"pnl_sub_{suffix}",
        email=f"pnl_{suffix}@test.com",
        name=f"PnL User {suffix}",
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await db.flush()
    return user


def _cc_create(
    symbol: str = "AAPL",
    contracts: int = 1,
    strike: str = "185.00",
    expiration: date = date(2026, 8, 15),
    open_date: date = date(2026, 6, 1),
    premium_received: str = "180.00",
    fees: str = "1.30",
    stock_id: int | None = None,
) -> OptionPositionCreate:
    return OptionPositionCreate(
        strategy=Strategy.COVERED_CALL,
        symbol=symbol,
        contracts=contracts,
        strike=Decimal(strike),
        expiration=expiration,
        open_date=open_date,
        premium_received=Decimal(premium_received),
        fees=Decimal(fees),
        stock_id=stock_id,
    )


def _csp_create(
    symbol: str = "AAPL",
    contracts: int = 1,
    strike: str = "175.00",
    expiration: date = date(2026, 9, 19),
    open_date: date = date(2026, 6, 1),
    premium_received: str = "350.00",
    fees: str = "1.30",
) -> OptionPositionCreate:
    return OptionPositionCreate(
        strategy=Strategy.CASH_SECURED_PUT,
        symbol=symbol,
        contracts=contracts,
        strike=Decimal(strike),
        expiration=expiration,
        open_date=open_date,
        premium_received=Decimal(premium_received),
        fees=Decimal(fees),
    )


async def _entries(db: AsyncSession, position_id: int) -> list[LedgerEntry]:
    result = await db.execute(
        select(LedgerEntry)
        .where(LedgerEntry.position_id == position_id)
        .order_by(LedgerEntry.id)
    )
    return list(result.scalars().all())


# ── open position ─────────────────────────────────────────────────────────────


async def test_open_cc_creates_ledger(db: AsyncSession) -> None:
    user = await _make_user(db, "open_cc")
    pos = await pnl.open_position(db, user.id, _cc_create())

    entries = await _entries(db, pos.id)
    assert pos.status == PositionStatus.OPEN
    assert len(entries) == 2
    assert entries[0].entry_type == EntryType.PREMIUM_IN
    assert entries[0].amount == Decimal("180.00")
    assert entries[1].entry_type == EntryType.FEE
    assert entries[1].amount == Decimal("1.30")


async def test_open_csp_creates_ledger(db: AsyncSession) -> None:
    user = await _make_user(db, "open_csp")
    pos = await pnl.open_position(db, user.id, _csp_create())

    entries = await _entries(db, pos.id)
    assert pos.status == PositionStatus.OPEN
    assert len(entries) == 2
    assert entries[0].entry_type == EntryType.PREMIUM_IN
    assert entries[0].amount == Decimal("350.00")


async def test_open_no_fee_entry_when_fees_zero(db: AsyncSession) -> None:
    user = await _make_user(db, "open_zf")
    data = _cc_create(fees="0")
    pos = await pnl.open_position(db, user.id, data)

    entries = await _entries(db, pos.id)
    assert len(entries) == 1
    assert entries[0].entry_type == EntryType.PREMIUM_IN


# ── CC: expired worthless ─────────────────────────────────────────────────────


async def test_cc_expired_worthless(db: AsyncSession) -> None:
    """
    2 contracts, premium_received=$360 total, fees=$2.60
    Expired worthless — no new ledger entries.

    P&L = $360.00 - $2.60 = $357.40
    """
    user = await _make_user(db, "cc_exp")
    pos = await pnl.open_position(
        db, user.id,
        _cc_create(contracts=2, premium_received="360.00", fees="2.60"),
    )
    pos = await pnl.mark_expired(db, pos, date(2026, 8, 15))

    assert pos.status == PositionStatus.CLOSED_EXPIRED
    assert pos.close_date == date(2026, 8, 15)

    entries = await _entries(db, pos.id)
    assert len(entries) == 2  # PREMIUM_IN + FEE; no new entries at expiry

    result = await pnl.realized_pnl(db, pos.id)
    assert result == Decimal("357.40")


# ── CC: bought to close ───────────────────────────────────────────────────────


async def test_cc_buy_to_close(db: AsyncSession) -> None:
    """
    1 contract, premium=$180, open_fees=$1.30
    BTC: close_cost=$50, close_fees=$1.30

    P&L = $180.00 - $1.30 - $50.00 - $1.30 = $127.40
    """
    user = await _make_user(db, "cc_btc")
    pos = await pnl.open_position(db, user.id, _cc_create())
    pos = await pnl.buy_to_close(db, pos, Decimal("50.00"), Decimal("1.30"), date(2026, 7, 15))

    assert pos.status == PositionStatus.CLOSED_BOUGHT_BACK
    assert pos.close_cost == Decimal("50.00")

    types = [e.entry_type for e in await _entries(db, pos.id)]
    assert types == [EntryType.PREMIUM_IN, EntryType.FEE, EntryType.BUYBACK_OUT, EntryType.FEE]

    assert await pnl.realized_pnl(db, pos.id) == Decimal("127.40")


# ── CC: assigned (profit — cost basis < strike) ───────────────────────────────


async def test_cc_assigned_profit(db: AsyncSession) -> None:
    """
    1 contract, $185 strike, premium=$180, fees=$1.30
    Assigned with avg_cost_basis=$150.

    STOCK_PNL = ($185 - $150) × 100 × 1 = $3,500.00
    P&L = $180.00 - $1.30 + $3,500.00 = $3,678.70
    """
    user = await _make_user(db, "cc_asgn_profit")
    pos = await pnl.open_position(db, user.id, _cc_create())
    pos = await pnl.mark_assigned(db, pos, date(2026, 8, 15), avg_cost_basis=Decimal("150.00"))

    assert pos.status == PositionStatus.ASSIGNED
    assert pos.assigned is True

    entries = await _entries(db, pos.id)
    stock_pnl_entry = next(e for e in entries if e.entry_type == EntryType.STOCK_PNL)
    assert stock_pnl_entry.amount == Decimal("3500.00")

    assert await pnl.realized_pnl(db, pos.id) == Decimal("3678.70")


async def test_cc_assigned_loss(db: AsyncSession) -> None:
    """
    1 contract, $185 strike, premium=$180, fees=$1.30
    Assigned with avg_cost_basis=$200 (bought high, call was exercised at lower strike).

    STOCK_PNL = ($185 - $200) × 100 × 1 = -$1,500.00
    P&L = $180.00 - $1.30 - $1,500.00 = -$1,321.30
    """
    user = await _make_user(db, "cc_asgn_loss")
    pos = await pnl.open_position(db, user.id, _cc_create())
    pos = await pnl.mark_assigned(db, pos, date(2026, 8, 15), avg_cost_basis=Decimal("200.00"))

    entries = await _entries(db, pos.id)
    stock_pnl_entry = next(e for e in entries if e.entry_type == EntryType.STOCK_PNL)
    assert stock_pnl_entry.amount == Decimal("-1500.00")

    assert await pnl.realized_pnl(db, pos.id) == Decimal("-1321.30")


async def test_cc_assign_requires_cost_basis(db: AsyncSession) -> None:
    user = await _make_user(db, "cc_asgn_nobasis")
    pos = await pnl.open_position(db, user.id, _cc_create())
    with pytest.raises(ValueError, match="avg_cost_basis"):
        await pnl.mark_assigned(db, pos, date(2026, 8, 15), avg_cost_basis=None)


# ── CSP: expired worthless ────────────────────────────────────────────────────


async def test_csp_expired_worthless(db: AsyncSession) -> None:
    """
    1 contract, $175 strike, premium=$350, fees=$1.30

    P&L = $350.00 - $1.30 = $348.70
    """
    user = await _make_user(db, "csp_exp")
    pos = await pnl.open_position(db, user.id, _csp_create())
    pos = await pnl.mark_expired(db, pos, date(2026, 9, 19))

    assert pos.status == PositionStatus.CLOSED_EXPIRED
    assert await pnl.realized_pnl(db, pos.id) == Decimal("348.70")


# ── CSP: bought to close ──────────────────────────────────────────────────────


async def test_csp_buy_to_close(db: AsyncSession) -> None:
    """
    1 contract, $175 strike, premium=$350, fees=$1.30
    BTC: close_cost=$100, close_fees=$1.30

    P&L = $350.00 - $1.30 - $100.00 - $1.30 = $247.40
    """
    user = await _make_user(db, "csp_btc")
    pos = await pnl.open_position(db, user.id, _csp_create())
    pos = await pnl.buy_to_close(db, pos, Decimal("100.00"), Decimal("1.30"), date(2026, 7, 15))

    assert pos.status == PositionStatus.CLOSED_BOUGHT_BACK
    assert await pnl.realized_pnl(db, pos.id) == Decimal("247.40")


# ── CSP: assigned ────────────────────────────────────────────────────────────


async def test_csp_assigned(db: AsyncSession) -> None:
    """
    1 contract, $175 strike, premium=$350, fees=$1.30
    Assigned: cash deployed = $175 × 100 × 1 = $17,500 (balance-sheet).

    P&L = $350.00 - $1.30 = $348.70  (ASSIGNMENT not included in P&L)
    Effective basis = $175 - ($350 - $1.30) / 100 = $175 - $3.487 = $171.513
    """
    user = await _make_user(db, "csp_asgn")
    pos = await pnl.open_position(db, user.id, _csp_create())
    pos = await pnl.mark_assigned(db, pos, date(2026, 9, 19))

    assert pos.status == PositionStatus.ASSIGNED
    assert pos.assigned is True

    entries = await _entries(db, pos.id)
    asgn = next(e for e in entries if e.entry_type == EntryType.ASSIGNMENT)
    assert asgn.amount == Decimal("17500.00")

    # ASSIGNMENT is balance-sheet — not counted in realized P&L
    assert await pnl.realized_pnl(db, pos.id) == Decimal("348.70")


# ── roll (CC) ─────────────────────────────────────────────────────────────────


async def test_cc_roll(db: AsyncSession) -> None:
    """
    Original leg: $185 strike, exp 2026-08-15, premium=$180, fees=$1.30
    Roll on 2026-07-15: close_cost=$40, close_fees=$1.30
                         new_strike=$190, new_exp=2026-09-19
                         new_premium=$200, new_fees=$1.30

    Old leg P&L = $180 - $1.30 - $40 - $1.30 = $137.40
    New leg P&L (open) = $200 - $1.30 = $198.70  (not yet realized)
    """
    user = await _make_user(db, "cc_roll")
    original = await pnl.open_position(db, user.id, _cc_create())

    closed, new_leg = await pnl.roll(
        db,
        original,
        close_cost=Decimal("40.00"),
        close_fees=Decimal("1.30"),
        close_date=date(2026, 7, 15),
        new_strike=Decimal("190.00"),
        new_expiration=date(2026, 9, 19),
        new_premium_received=Decimal("200.00"),
        new_fees=Decimal("1.30"),
    )

    # Status transitions
    assert closed.status == PositionStatus.ROLLED
    assert closed.rolled_to_id == new_leg.id
    assert new_leg.status == PositionStatus.OPEN
    assert new_leg.strike == Decimal("190.00")

    # Old leg ledger: PREMIUM_IN, FEE, BUYBACK_OUT, FEE
    old_entries = await _entries(db, closed.id)
    assert [e.entry_type for e in old_entries] == [
        EntryType.PREMIUM_IN,
        EntryType.FEE,
        EntryType.BUYBACK_OUT,
        EntryType.FEE,
    ]
    assert old_entries[2].amount == Decimal("40.00")  # BUYBACK_OUT

    # New leg ledger: PREMIUM_IN, FEE
    new_entries = await _entries(db, new_leg.id)
    assert [e.entry_type for e in new_entries] == [EntryType.PREMIUM_IN, EntryType.FEE]
    assert new_entries[0].amount == Decimal("200.00")

    assert await pnl.realized_pnl(db, closed.id) == Decimal("137.40")
    assert await pnl.realized_pnl(db, new_leg.id) == Decimal("198.70")


# ── lifecycle guards ──────────────────────────────────────────────────────────


async def test_cannot_btc_closed_position(db: AsyncSession) -> None:
    user = await _make_user(db, "guard_btc")
    pos = await pnl.open_position(db, user.id, _cc_create())
    await pnl.mark_expired(db, pos, date(2026, 8, 15))
    with pytest.raises(ValueError, match="cannot"):
        await pnl.buy_to_close(db, pos, Decimal("10"), Decimal("0"), date(2026, 8, 15))


async def test_cannot_expire_closed_position(db: AsyncSession) -> None:
    user = await _make_user(db, "guard_exp")
    pos = await pnl.open_position(db, user.id, _csp_create())
    await pnl.buy_to_close(db, pos, Decimal("50"), Decimal("0"), date(2026, 7, 1))
    with pytest.raises(ValueError, match="cannot"):
        await pnl.mark_expired(db, pos, date(2026, 9, 19))


async def test_cannot_roll_closed_position(db: AsyncSession) -> None:
    user = await _make_user(db, "guard_roll")
    pos = await pnl.open_position(db, user.id, _cc_create())
    await pnl.mark_expired(db, pos, date(2026, 8, 15))
    with pytest.raises(ValueError, match="cannot"):
        await pnl.roll(
            db, pos,
            close_cost=Decimal("0"), close_fees=Decimal("0"),
            close_date=date(2026, 8, 15),
            new_strike=Decimal("190"), new_expiration=date(2026, 9, 19),
            new_premium_received=Decimal("100"), new_fees=Decimal("0"),
        )


# ── API endpoint tests ────────────────────────────────────────────────────────


async def test_api_stocks_crud(client: AsyncClient, db: AsyncSession) -> None:
    user = await _make_user(db, "api_stocks")
    await db.commit()
    token = create_access_token(user.id)
    cookies = {"access_token": token}

    async with client as c:
        # Create
        resp = await c.post(
            "/api/stocks",
            json={"symbol": "aapl", "shares_owned": "100", "avg_cost_basis": "150.00"},
            cookies=cookies,
        )
        assert resp.status_code == 201
        stock = resp.json()
        assert stock["symbol"] == "AAPL"
        sid = stock["id"]

        # List
        resp = await c.get("/api/stocks", cookies=cookies)
        assert resp.status_code == 200
        assert len(resp.json()) == 1

        # Get
        resp = await c.get(f"/api/stocks/{sid}", cookies=cookies)
        assert resp.json()["symbol"] == "AAPL"

        # Patch
        resp = await c.patch(
            f"/api/stocks/{sid}",
            json={"shares_owned": "200"},
            cookies=cookies,
        )
        assert Decimal(resp.json()["shares_owned"]) == Decimal("200")

        # Delete
        resp = await c.delete(f"/api/stocks/{sid}", cookies=cookies)
        assert resp.status_code == 204


async def test_api_positions_open_and_lifecycle(client: AsyncClient, db: AsyncSession) -> None:
    user = await _make_user(db, "api_pos")
    await db.commit()
    token = create_access_token(user.id)
    cookies = {"access_token": token}

    async with client as c:
        # Open a CSP
        resp = await c.post(
            "/api/positions",
            json={
                "strategy": "CASH_SECURED_PUT",
                "symbol": "NVDA",
                "contracts": 1,
                "strike": "130.00",
                "expiration": "2026-09-19",
                "open_date": "2026-06-15",
                "premium_received": "250.00",
                "fees": "1.30",
            },
            cookies=cookies,
        )
        assert resp.status_code == 201
        pos = resp.json()
        assert pos["status"] == "OPEN"
        pid = pos["id"]

        # Get single
        resp = await c.get(f"/api/positions/{pid}", cookies=cookies)
        assert resp.json()["symbol"] == "NVDA"

        # Mark expired
        resp = await c.post(
            f"/api/positions/{pid}/expire",
            json={"close_date": "2026-09-19"},
            cookies=cookies,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "CLOSED_EXPIRED"


async def test_api_lifecycle_wrong_user_returns_404(client: AsyncClient, db: AsyncSession) -> None:
    """User B cannot apply lifecycle actions to User A's positions."""
    user_a = await _make_user(db, "iso_a2")
    user_b = await _make_user(db, "iso_b2")
    await db.commit()

    pos = await pnl.open_position(db, user_a.id, _cc_create())

    token_b = create_access_token(user_b.id)
    async with client as c:
        resp = await c.post(
            f"/api/positions/{pos.id}/expire",
            json={"close_date": "2026-08-15"},
            cookies={"access_token": token_b},
        )
    assert resp.status_code == 404


async def test_api_btc_already_closed_returns_400(client: AsyncClient, db: AsyncSession) -> None:
    user = await _make_user(db, "api_guard")
    await db.commit()
    pos = await pnl.open_position(db, user.id, _cc_create())
    await pnl.mark_expired(db, pos, date(2026, 8, 15))

    token = create_access_token(user.id)
    async with client as c:
        resp = await c.post(
            f"/api/positions/{pos.id}/buy-to-close",
            json={"close_cost": "10.00", "fees": "0", "close_date": "2026-08-15"},
            cookies={"access_token": token},
        )
    assert resp.status_code == 400
