"""Phase 8 — ledger endpoint, yearly summary, CSV/Excel export, and
P&L reconciliation against dashboard KPIs."""
import csv
import io
import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401
from app.auth.jwt_utils import create_access_token
from app.db import get_db
from app.main import app
from app.models.ledger import EntryType, LedgerEntry
from app.models.position import OptionPosition, PositionStatus, Strategy
from app.models.user import User
from app.services.market.provider import get_market_provider

# ── helpers ───────────────────────────────────────────────────────────────────


def _uid() -> str:
    return uuid.uuid4().hex[:12]


def _auth(user: User) -> dict:
    return {"access_token": create_access_token(user.id)}


async def _make_user(db: AsyncSession) -> User:
    uid = _uid()
    u = User(google_sub=f"ldgr-{uid}", email=f"ldgr-{uid}@example.com", name="Ledger User")
    db.add(u)
    await db.flush()
    return u


def _open_pos(
    user_id: int,
    symbol: str = "AAPL",
    strategy: Strategy = Strategy.CASH_SECURED_PUT,
    strike: str = "150.00",
    premium: str = "200.00",
    fees: str = "1.00",
    status: PositionStatus = PositionStatus.CLOSED_EXPIRED,
    open_date: date = date(2026, 4, 1),
) -> OptionPosition:
    return OptionPosition(
        user_id=user_id,
        strategy=strategy,
        status=status,
        symbol=symbol,
        contracts=1,
        strike=Decimal(strike),
        expiration=date(2026, 6, 20),
        open_date=open_date,
        premium_received=Decimal(premium),
        fees=Decimal(fees),
        assigned=False,
    )


def _ledger(
    user_id: int,
    position_id: int,
    entry_type: EntryType,
    amount: str,
    occurred_on: date = date(2026, 4, 1),
    memo: str = "",
) -> LedgerEntry:
    return LedgerEntry(
        user_id=user_id,
        position_id=position_id,
        entry_type=entry_type,
        amount=Decimal(amount),
        currency="USD",
        occurred_on=occurred_on,
        memo=memo,
    )


# ── fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def client(db: AsyncSession):
    async def _db():
        yield db

    def _no_market():
        raise RuntimeError("market provider not expected in ledger tests")

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_market_provider] = _no_market
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


# ── list endpoint ─────────────────────────────────────────────────────────────


async def test_ledger_empty(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger", cookies=_auth(u))
    assert resp.status_code == 200
    assert resp.json() == []


async def test_ledger_returns_entries_with_symbol(
    client: AsyncClient, db: AsyncSession
) -> None:
    """
    One closed CSP (AAPL 150, premium=$200, fees=$1).
    Ledger should return 2 rows with symbol="AAPL" and strategy="CASH_SECURED_PUT".
    """
    u = await _make_user(db)
    pos = _open_pos(u.id)
    db.add(pos)
    await db.flush()
    db.add(_ledger(u.id, pos.id, EntryType.PREMIUM_IN, "200.00"))
    db.add(_ledger(u.id, pos.id, EntryType.FEE, "1.00"))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger", cookies=_auth(u))
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 2
    for row in rows:
        assert row["symbol"] == "AAPL"
        assert row["strategy"] == "CASH_SECURED_PUT"
        assert row["position_status"] == "CLOSED_EXPIRED"


async def test_ledger_filter_by_year(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    pos = _open_pos(u.id)
    db.add(pos)
    await db.flush()
    db.add(_ledger(u.id, pos.id, EntryType.PREMIUM_IN, "200.00", date(2025, 12, 1)))
    db.add(_ledger(u.id, pos.id, EntryType.PREMIUM_IN, "300.00", date(2026, 4, 1)))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger?year=2025", cookies=_auth(u))
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert Decimal(rows[0]["amount"]) == Decimal("200.00")


async def test_ledger_filter_by_symbol(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    aapl = _open_pos(u.id, symbol="AAPL")
    msft = _open_pos(u.id, symbol="MSFT")
    db.add(aapl)
    db.add(msft)
    await db.flush()
    db.add(_ledger(u.id, aapl.id, EntryType.PREMIUM_IN, "200.00"))
    db.add(_ledger(u.id, msft.id, EntryType.PREMIUM_IN, "350.00"))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger?symbol=MSFT", cookies=_auth(u))
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["symbol"] == "MSFT"


async def test_ledger_filter_by_entry_type(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    pos = _open_pos(u.id, status=PositionStatus.CLOSED_BOUGHT_BACK)
    db.add(pos)
    await db.flush()
    db.add(_ledger(u.id, pos.id, EntryType.PREMIUM_IN, "200.00"))
    db.add(_ledger(u.id, pos.id, EntryType.FEE, "1.00"))
    db.add(_ledger(u.id, pos.id, EntryType.BUYBACK_OUT, "50.00"))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger?entry_type=FEE", cookies=_auth(u))
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["entry_type"] == "FEE"


async def test_ledger_user_isolation(client: AsyncClient, db: AsyncSession) -> None:
    u1 = await _make_user(db)
    u2 = await _make_user(db)
    pos1 = _open_pos(u1.id)
    pos2 = _open_pos(u2.id)
    db.add(pos1)
    db.add(pos2)
    await db.flush()
    db.add(_ledger(u1.id, pos1.id, EntryType.PREMIUM_IN, "200.00"))
    db.add(_ledger(u2.id, pos2.id, EntryType.PREMIUM_IN, "999.00"))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger", cookies=_auth(u1))
    rows = resp.json()
    assert len(rows) == 1
    assert Decimal(rows[0]["amount"]) == Decimal("200.00")


# ── yearly summary ────────────────────────────────────────────────────────────


async def test_yearly_summary_single_year(client: AsyncClient, db: AsyncSession) -> None:
    """
    One closed CSP: PREMIUM_IN=200, FEE=1.
    realized_pnl = 200 - 1 = 199
    premium_in=200, buybacks=0, fees=1
    """
    u = await _make_user(db)
    pos = _open_pos(u.id, premium="200.00", fees="1.00")
    db.add(pos)
    await db.flush()
    db.add(_ledger(u.id, pos.id, EntryType.PREMIUM_IN, "200.00"))
    db.add(_ledger(u.id, pos.id, EntryType.FEE, "1.00"))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger/summary", cookies=_auth(u))
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    row = data[0]
    assert row["year"] == 2026
    assert Decimal(row["realized_pnl"]) == Decimal("199")
    assert Decimal(row["premium_in"]) == Decimal("200")
    assert Decimal(row["fees"]) == Decimal("1")
    assert Decimal(row["buybacks"]) == Decimal("0")


async def test_yearly_summary_two_years(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    pos25 = _open_pos(u.id, open_date=date(2025, 6, 1))
    pos26 = _open_pos(u.id, open_date=date(2026, 4, 1))
    db.add(pos25)
    db.add(pos26)
    await db.flush()
    db.add(_ledger(u.id, pos25.id, EntryType.PREMIUM_IN, "300.00", date(2025, 6, 1)))
    db.add(_ledger(u.id, pos25.id, EntryType.FEE, "2.00", date(2025, 6, 1)))
    db.add(_ledger(u.id, pos26.id, EntryType.PREMIUM_IN, "200.00", date(2026, 4, 1)))
    db.add(_ledger(u.id, pos26.id, EntryType.FEE, "1.00", date(2026, 4, 1)))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger/summary", cookies=_auth(u))
    data = resp.json()
    assert len(data) == 2
    by_year = {row["year"]: row for row in data}
    assert Decimal(by_year[2025]["realized_pnl"]) == Decimal("298")
    assert Decimal(by_year[2026]["realized_pnl"]) == Decimal("199")


async def test_yearly_summary_assignment_excluded(
    client: AsyncClient, db: AsyncSession
) -> None:
    """ASSIGNMENT entries (balance-sheet) must not appear in yearly totals."""
    u = await _make_user(db)
    pos = _open_pos(u.id, strategy=Strategy.CASH_SECURED_PUT, status=PositionStatus.ASSIGNED)
    db.add(pos)
    await db.flush()
    db.add(_ledger(u.id, pos.id, EntryType.PREMIUM_IN, "200.00"))
    db.add(_ledger(u.id, pos.id, EntryType.FEE, "1.00"))
    db.add(_ledger(u.id, pos.id, EntryType.ASSIGNMENT, "15000.00"))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger/summary", cookies=_auth(u))
    data = resp.json()
    assert len(data) == 1
    row = data[0]
    # realized = 200 - 1 = 199; ASSIGNMENT skipped
    assert Decimal(row["realized_pnl"]) == Decimal("199")
    assert Decimal(row["premium_in"]) == Decimal("200")


# ── CSV export ────────────────────────────────────────────────────────────────


async def test_csv_export_headers_and_rows(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    pos = _open_pos(u.id)
    db.add(pos)
    await db.flush()
    db.add(_ledger(u.id, pos.id, EntryType.PREMIUM_IN, "200.00"))
    db.add(_ledger(u.id, pos.id, EntryType.FEE, "1.00"))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger/export/csv", cookies=_auth(u))
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    assert 'filename="optstr_ledger.csv"' in resp.headers["content-disposition"]

    reader = list(csv.DictReader(io.StringIO(resp.text)))
    assert len(reader) == 2
    types = {row["entry_type"] for row in reader}
    assert types == {"PREMIUM_IN", "FEE"}


async def test_csv_reconciles_with_dashboard_realized_pnl(
    client: AsyncClient, db: AsyncSession
) -> None:
    """
    Portfolio (all terminal):
      CC AAPL 185 — PREMIUM_IN=$180, FEE=$1.30, expired worthless
        realized = 180 - 1.30 = 178.70
      CSP AAPL 175 — PREMIUM_IN=$350, FEE=$1.30, bought back for $80
        realized = 350 - 80 - 1.30 - 1.00 = 267.70 (close fee $1.00)
      Total realized = 178.70 + 267.70 = 446.40

    The dashboard /kpis realized_pnl must equal the sum of signed_amount
    for terminal-position entries in the CSV export.
    """
    from app.services.market.provider import get_market_provider

    class _NullProvider:
        async def get_quote(self, symbol):
            raise NotImplementedError

        async def get_history(self, symbol, period, interval):
            raise NotImplementedError

        async def get_expirations(self, symbol):
            raise NotImplementedError

        async def get_option_chain(self, symbol, expiration):
            raise NotImplementedError

    app.dependency_overrides[get_market_provider] = _NullProvider

    u = await _make_user(db)

    # CC — expired
    cc = OptionPosition(
        user_id=u.id, strategy=Strategy.COVERED_CALL,
        status=PositionStatus.CLOSED_EXPIRED, symbol="AAPL",
        contracts=1, strike=Decimal("185"), expiration=date(2026, 6, 20),
        open_date=date(2026, 4, 1), premium_received=Decimal("180.00"),
        fees=Decimal("1.30"), assigned=False,
    )
    db.add(cc)
    await db.flush()
    db.add(_ledger(u.id, cc.id, EntryType.PREMIUM_IN, "180.00", date(2026, 4, 1)))
    db.add(_ledger(u.id, cc.id, EntryType.FEE, "1.30", date(2026, 4, 1)))

    # CSP — bought back
    csp = OptionPosition(
        user_id=u.id, strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.CLOSED_BOUGHT_BACK, symbol="AAPL",
        contracts=1, strike=Decimal("175"), expiration=date(2026, 6, 20),
        open_date=date(2026, 5, 1), premium_received=Decimal("350.00"),
        fees=Decimal("2.30"), close_cost=Decimal("80.00"), assigned=False,
    )
    db.add(csp)
    await db.flush()
    db.add(_ledger(u.id, csp.id, EntryType.PREMIUM_IN, "350.00", date(2026, 5, 1)))
    db.add(_ledger(u.id, csp.id, EntryType.FEE, "1.30", date(2026, 5, 1)))
    db.add(_ledger(u.id, csp.id, EntryType.BUYBACK_OUT, "80.00", date(2026, 6, 1)))
    db.add(_ledger(u.id, csp.id, EntryType.FEE, "1.00", date(2026, 6, 1)))

    await db.commit()

    async with client as c:
        kpis_resp = await c.get("/api/dashboard/kpis", cookies=_auth(u))
        csv_resp = await c.get("/api/ledger/export/csv", cookies=_auth(u))

    assert kpis_resp.status_code == 200
    assert csv_resp.status_code == 200

    dashboard_realized = Decimal(kpis_resp.json()["realized_pnl"])

    _TERMINAL_STATUSES = {"CLOSED_EXPIRED", "CLOSED_BOUGHT_BACK", "ASSIGNED"}
    _INCOME_TYPES = {"PREMIUM_IN", "STOCK_PNL", "DIVIDEND"}
    _COST_TYPES = {"BUYBACK_OUT", "FEE"}

    csv_realized = Decimal("0")
    for row in csv.DictReader(io.StringIO(csv_resp.text)):
        if row["position_status"] not in _TERMINAL_STATUSES:
            continue
        et = row["entry_type"]
        amt = Decimal(row["amount"])
        if et in _INCOME_TYPES:
            csv_realized += amt
        elif et in _COST_TYPES:
            csv_realized -= amt
        elif et == "ADJUSTMENT":
            csv_realized += amt

    assert csv_realized == dashboard_realized
    # Also verify the hand-calculated total
    # CC: 180 - 1.30 = 178.70
    # CSP: 350 - 1.30 - 80 - 1.00 = 267.70
    assert dashboard_realized == Decimal("446.40")


# ── Excel export ──────────────────────────────────────────────────────────────


async def test_xlsx_export_returns_file(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    pos = _open_pos(u.id)
    db.add(pos)
    await db.flush()
    db.add(_ledger(u.id, pos.id, EntryType.PREMIUM_IN, "200.00"))
    await db.commit()

    async with client as c:
        resp = await c.get("/api/ledger/export/xlsx", cookies=_auth(u))
    assert resp.status_code == 200
    ct = resp.headers["content-type"]
    assert "spreadsheetml" in ct
    assert 'filename="optstr_ledger.xlsx"' in resp.headers["content-disposition"]
    # Verify it's a valid xlsx (PK zip magic bytes)
    assert resp.content[:2] == b"PK"


async def test_xlsx_export_with_filters_in_filename(
    client: AsyncClient, db: AsyncSession
) -> None:
    u = await _make_user(db)
    pos = _open_pos(u.id, symbol="SPY")
    db.add(pos)
    await db.flush()
    db.add(_ledger(u.id, pos.id, EntryType.PREMIUM_IN, "150.00"))
    await db.commit()

    async with client as c:
        resp = await c.get(
            "/api/ledger/export/xlsx?year=2026&symbol=SPY", cookies=_auth(u)
        )
    assert resp.status_code == 200
    assert 'filename="optstr_ledger_SPY_2026.xlsx"' in resp.headers["content-disposition"]
