"""
Phase 5 tests: pure-function golden-value tests for services/metrics.py
and integration tests for the /api/dashboard/* endpoints.

Hand-computed expected values are documented inline.
"""
import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.main import app
from app.models.ledger import EntryType, LedgerEntry
from app.models.position import OptionPosition, PositionStatus, Strategy
from app.models.user import User
from app.services import metrics
from app.services.market.provider import get_market_provider
from app.services.market.types import OptionChain, OptionContract

# ── helpers ────────────────────────────────────────────────────────────────────


def _pos(**kwargs) -> SimpleNamespace:
    """Minimal fake OptionPosition for pure-function tests."""
    defaults = dict(
        strategy=Strategy.CASH_SECURED_PUT,
        contracts=1,
        strike=Decimal("150"),
        expiration=date(2026, 8, 15),
        open_date=date(2026, 7, 1),
        close_date=None,
        premium_received=Decimal("300"),
        fees=Decimal("2"),
        close_cost=None,
        assigned=False,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


# ── DTE ────────────────────────────────────────────────────────────────────────


def test_dte_future():
    assert metrics.dte(date(2026, 7, 25), date(2026, 7, 15)) == 10


def test_dte_past():
    assert metrics.dte(date(2026, 7, 10), date(2026, 7, 15)) == -5


def test_dte_same_day():
    assert metrics.dte(date(2026, 7, 15), date(2026, 7, 15)) == 0


# ── net_premium ────────────────────────────────────────────────────────────────


def test_net_premium_open_position():
    # premium=600, fees=2, close_cost=None → 600 - 2 = 598
    pos = _pos(premium_received=Decimal("600"), fees=Decimal("2"), close_cost=None)
    assert metrics.net_premium(pos) == Decimal("598")


def test_net_premium_closed_position():
    # premium=600, fees=2, close_cost=50 → 600 - 2 - 50 = 548
    pos = _pos(
        premium_received=Decimal("600"), fees=Decimal("2"), close_cost=Decimal("50")
    )
    assert metrics.net_premium(pos) == Decimal("548")


def test_net_premium_zero_fees():
    pos = _pos(premium_received=Decimal("200"), fees=Decimal("0"), close_cost=None)
    assert metrics.net_premium(pos) == Decimal("200")


# ── capital_at_risk ─────────────────────────────────────────────────────────────


def test_capital_at_risk_csp():
    # strike=50, contracts=2 → 50 × 200 = 10,000
    pos = _pos(strategy=Strategy.CASH_SECURED_PUT, strike=Decimal("50"), contracts=2)
    assert metrics.capital_at_risk(pos) == Decimal("10000")


def test_capital_at_risk_cc_with_basis():
    # avg_cost_basis=85, contracts=1 → 85 × 100 = 8,500
    pos = _pos(strategy=Strategy.COVERED_CALL, strike=Decimal("100"), contracts=1)
    assert metrics.capital_at_risk(pos, avg_cost_basis=Decimal("85")) == Decimal("8500")


def test_capital_at_risk_cc_fallback_to_strike():
    # no avg_cost_basis, strike=100, contracts=1 → 100 × 100 = 10,000
    pos = _pos(strategy=Strategy.COVERED_CALL, strike=Decimal("100"), contracts=1)
    assert metrics.capital_at_risk(pos) == Decimal("10000")


# ── return_on_capital ──────────────────────────────────────────────────────────


def test_return_on_capital_normal():
    # 598 / 10,000 = 0.0598  (exact Decimal)
    roc = metrics.return_on_capital(Decimal("598"), Decimal("10000"))
    assert roc == Decimal("598") / Decimal("10000")


def test_return_on_capital_zero_capital():
    assert metrics.return_on_capital(Decimal("100"), Decimal("0")) == Decimal("0")


def test_return_on_capital_zero_premium():
    assert metrics.return_on_capital(Decimal("0"), Decimal("5000")) == Decimal("0")


# ── annualized_yield ───────────────────────────────────────────────────────────


def test_annualized_yield_30_day_csp():
    # ROC = 598/10,000 = 0.0598; days=30
    # yield = 0.0598 × 365/30  (exact Decimal arithmetic, no rounding)
    roc = Decimal("598") / Decimal("10000")
    yld = metrics.annualized_yield(roc, 30)
    expected = roc * Decimal("365") / Decimal("30")
    assert yld == expected


def test_annualized_yield_15_day_cc():
    # ROC = 147/5000 = 0.0294; days=15
    # yield = 0.0294 × 365/15
    roc = Decimal("147") / Decimal("5000")
    yld = metrics.annualized_yield(roc, 15)
    expected = roc * Decimal("365") / Decimal("15")
    assert yld == expected


def test_annualized_yield_zero_days():
    assert metrics.annualized_yield(Decimal("0.05"), 0) == Decimal("0")


def test_annualized_yield_negative_days():
    assert metrics.annualized_yield(Decimal("0.05"), -1) == Decimal("0")


# ── holding_period ─────────────────────────────────────────────────────────────


def test_holding_period_open():
    # open_date=2026-06-01, as_of=2026-07-01 → 30
    pos = _pos(open_date=date(2026, 6, 1), close_date=None)
    assert metrics.holding_period(pos, date(2026, 7, 1)) == 30


def test_holding_period_closed():
    # open_date=2026-06-01, close_date=2026-06-16 → 15
    pos = _pos(open_date=date(2026, 6, 1), close_date=date(2026, 6, 16))
    assert metrics.holding_period(pos, date(2026, 7, 1)) == 15


def test_holding_period_same_day_min_one():
    pos = _pos(open_date=date(2026, 6, 1), close_date=date(2026, 6, 1))
    assert metrics.holding_period(pos, date(2026, 6, 1)) == 1


# ── distance_to_strike ─────────────────────────────────────────────────────────


def test_distance_to_strike_above():
    # price=105, strike=100 → (105-100)/105 = 5/105
    d = metrics.distance_to_strike(Decimal("105"), Decimal("100"))
    assert d == Decimal("5") / Decimal("105")


def test_distance_to_strike_below():
    # price=95, strike=100 → (95-100)/95 = -5/95
    d = metrics.distance_to_strike(Decimal("95"), Decimal("100"))
    assert d == Decimal("-5") / Decimal("95")


def test_distance_to_strike_at_strike():
    assert metrics.distance_to_strike(Decimal("100"), Decimal("100")) == Decimal("0")


def test_distance_to_strike_zero_price():
    assert metrics.distance_to_strike(Decimal("0"), Decimal("100")) == Decimal("0")


# ── assignment_risk_proxy ──────────────────────────────────────────────────────


def test_assignment_risk_with_positive_delta():
    risk = metrics.assignment_risk_proxy(
        Decimal("105"), Decimal("100"), Strategy.COVERED_CALL, delta=0.65
    )
    assert risk == 0.65


def test_assignment_risk_with_negative_delta():
    # abs(-0.35) = 0.35
    risk = metrics.assignment_risk_proxy(
        Decimal("95"), Decimal("100"), Strategy.CASH_SECURED_PUT, delta=-0.35
    )
    assert risk == 0.35


def test_assignment_risk_delta_clamped():
    # delta > 1 shouldn't happen but clamp to 1.0
    risk = metrics.assignment_risk_proxy(
        Decimal("200"), Decimal("100"), Strategy.COVERED_CALL, delta=1.2
    )
    assert risk == 1.0


def test_assignment_risk_cc_itm_no_delta():
    # price=110, strike=100 → itm_pct=(110-100)/100=0.1, risk = 0.1+0.5 = 0.6
    risk = metrics.assignment_risk_proxy(
        Decimal("110"), Decimal("100"), Strategy.COVERED_CALL
    )
    assert abs(risk - 0.6) < 1e-9


def test_assignment_risk_csp_itm_no_delta():
    # price=90, strike=100 → itm_pct=(100-90)/100=0.1, risk = 0.1+0.5 = 0.6
    risk = metrics.assignment_risk_proxy(
        Decimal("90"), Decimal("100"), Strategy.CASH_SECURED_PUT
    )
    assert abs(risk - 0.6) < 1e-9


def test_assignment_risk_cc_otm_no_delta():
    # price=90, strike=100 → itm_pct=(90-100)/100=-0.1, risk = -0.1+0.5 = 0.4
    risk = metrics.assignment_risk_proxy(
        Decimal("90"), Decimal("100"), Strategy.COVERED_CALL
    )
    assert abs(risk - 0.4) < 1e-9


def test_assignment_risk_atm_no_delta():
    # price=strike → itm_pct=0, risk=0.5
    risk = metrics.assignment_risk_proxy(
        Decimal("100"), Decimal("100"), Strategy.CASH_SECURED_PUT
    )
    assert abs(risk - 0.5) < 1e-9


def test_assignment_risk_deep_otm_clamps_to_zero():
    # price=50, strike=100, CC (very deep OTM) → itm_pct=-0.5, risk=0.0
    risk = metrics.assignment_risk_proxy(
        Decimal("50"), Decimal("100"), Strategy.COVERED_CALL
    )
    assert risk == 0.0


# ── unrealized_pnl ─────────────────────────────────────────────────────────────


def test_unrealized_pnl_profitable():
    # premium=300, fees=1.50, contracts=2, mark=0.50/share
    # buyback = 0.50 × 200 = 100
    # unrealized = 300 - 1.50 - 100 = 198.50
    pos = _pos(
        premium_received=Decimal("300"), fees=Decimal("1.50"), contracts=2
    )
    assert metrics.unrealized_pnl(pos, Decimal("0.50")) == Decimal("198.50")


def test_unrealized_pnl_loss():
    # premium=200, fees=1, contracts=1, mark=2.50/share
    # buyback = 2.50 × 100 = 250
    # unrealized = 200 - 1 - 250 = -51
    pos = _pos(premium_received=Decimal("200"), fees=Decimal("1"), contracts=1)
    assert metrics.unrealized_pnl(pos, Decimal("2.50")) == Decimal("-51")


def test_unrealized_pnl_zero_mark():
    # mark=0 → full premium minus fees is the gain
    pos = _pos(premium_received=Decimal("500"), fees=Decimal("2"), contracts=1)
    assert metrics.unrealized_pnl(pos, Decimal("0")) == Decimal("498")


# ── position_annualized_yield (composite) ──────────────────────────────────────


def test_position_annualized_yield_csp_expired():
    # CSP: strike=50, contracts=2, premium=600, fees=2
    # opened 2026-05-01, closed 2026-05-31 (30 days)
    # net = 600 - 2 = 598
    # capital = 50 × 200 = 10,000
    # roc = 598/10,000 = 0.0598
    # yield = 0.0598 × 365/30
    pos = _pos(
        strategy=Strategy.CASH_SECURED_PUT,
        strike=Decimal("50"),
        contracts=2,
        premium_received=Decimal("600"),
        fees=Decimal("2"),
        close_cost=None,
        open_date=date(2026, 5, 1),
        close_date=date(2026, 5, 31),
    )
    yld = metrics.position_annualized_yield(pos, date(2026, 5, 31))
    roc = Decimal("598") / Decimal("10000")
    expected = roc * Decimal("365") / Decimal("30")
    assert yld == expected


# ── dashboard API integration tests ───────────────────────────────────────────


class _MockProvider:
    """Returns a fixed option chain for AAPL 2026-09-19 with strike=150."""

    async def get_quote(self, symbol):  # type: ignore[override]
        raise NotImplementedError

    async def get_price_history(self, *args):  # type: ignore[override]
        raise NotImplementedError

    async def get_option_expirations(self, *args):  # type: ignore[override]
        raise NotImplementedError

    async def get_option_chain(self, symbol, expiration):  # type: ignore[override]
        return OptionChain(
            symbol=symbol,
            expiration=expiration,
            calls=[],
            puts=[
                OptionContract(
                    strike=Decimal("150"),
                    bid=Decimal("1.00"),
                    ask=Decimal("1.20"),
                )
            ],
        )


@pytest.fixture
def client(db: AsyncSession):
    async def _override_db():
        yield db

    def _override_provider():
        return _MockProvider()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_market_provider] = _override_provider
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


def _auth(user: User) -> dict:
    from app.auth.jwt_utils import create_access_token
    return {"access_token": create_access_token(user.id)}


def _uid() -> str:
    return uuid.uuid4().hex[:12]


@pytest.fixture
async def user(db: AsyncSession) -> User:
    uid = _uid()
    u = User(google_sub=f"metrics-{uid}", email=f"metrics-{uid}@example.com", name="Metrics User")
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def test_dashboard_empty_kpis(client, user):
    """No positions → all zeros."""
    resp = await client.get("/api/dashboard/kpis", cookies=_auth(user))
    assert resp.status_code == 200
    data = resp.json()
    assert Decimal(data["total_premium_all_time"]) == Decimal("0")
    assert Decimal(data["realized_pnl"]) == Decimal("0")
    assert data["open_positions_count"] == 0
    assert Decimal(data["win_rate"]) == Decimal("0")


async def test_dashboard_monthly_income_empty(client, user):
    resp = await client.get("/api/dashboard/monthly-income", cookies=_auth(user))
    assert resp.status_code == 200
    assert resp.json() == []


async def test_dashboard_pnl_curve_empty(client, user):
    resp = await client.get("/api/dashboard/pnl-curve", cookies=_auth(user))
    assert resp.status_code == 200
    assert resp.json() == []


async def test_dashboard_kpis_with_positions(db: AsyncSession, client, user):
    """
    Fixture portfolio:
      Pos A — CSP AAPL 150 (2 contracts), premium=$600 total, fees=$2 → opened+expired
      Pos B — CSP AAPL 150 (1 contract), premium=$200 total, fees=$1 → OPEN

    Hand-computed expectations:
      total_premium_all_time = 600 + 200 = 800
      realized_pnl = (600 - 2) = 598  [Pos A: PREMIUM_IN - FEE]
      open_positions_count = 1
      win_rate = 100%  (1 terminal position, 1 win)
      unrealized_pnl for Pos B:
        mock mark = mid(1.00, 1.20) = 1.10/share
        buyback = 1.10 × 100 × 1 = 110
        unrealized = 200 - 1 - 110 = 89
    """
    # Pos A — expired worthless
    pos_a = OptionPosition(
        user_id=user.id,
        strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.CLOSED_EXPIRED,
        symbol="AAPL",
        contracts=2,
        strike=Decimal("150"),
        expiration=date(2026, 5, 16),
        open_date=date(2026, 4, 16),
        close_date=date(2026, 5, 16),
        premium_received=Decimal("600"),
        fees=Decimal("2"),
        assigned=False,
    )
    db.add(pos_a)
    await db.flush()

    db.add(LedgerEntry(
        user_id=user.id, position_id=pos_a.id,
        entry_type=EntryType.PREMIUM_IN, amount=Decimal("600"),
        currency="USD", occurred_on=date(2026, 4, 16), memo="open",
    ))
    db.add(LedgerEntry(
        user_id=user.id, position_id=pos_a.id,
        entry_type=EntryType.FEE, amount=Decimal("2"),
        currency="USD", occurred_on=date(2026, 4, 16), memo="open fees",
    ))

    # Pos B — still OPEN
    pos_b = OptionPosition(
        user_id=user.id,
        strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.OPEN,
        symbol="AAPL",
        contracts=1,
        strike=Decimal("150"),
        expiration=date(2026, 9, 19),
        open_date=date(2026, 6, 1),
        premium_received=Decimal("200"),
        fees=Decimal("1"),
        assigned=False,
    )
    db.add(pos_b)
    await db.flush()

    db.add(LedgerEntry(
        user_id=user.id, position_id=pos_b.id,
        entry_type=EntryType.PREMIUM_IN, amount=Decimal("200"),
        currency="USD", occurred_on=date(2026, 6, 1), memo="open",
    ))
    db.add(LedgerEntry(
        user_id=user.id, position_id=pos_b.id,
        entry_type=EntryType.FEE, amount=Decimal("1"),
        currency="USD", occurred_on=date(2026, 6, 1), memo="open fees",
    ))

    await db.commit()

    resp = await client.get("/api/dashboard/kpis", cookies=_auth(user))
    assert resp.status_code == 200
    data = resp.json()

    assert Decimal(data["total_premium_all_time"]) == Decimal("800")
    assert Decimal(data["realized_pnl"]) == Decimal("598")
    assert data["open_positions_count"] == 1
    assert Decimal(data["win_rate"]) == Decimal("100.00")

    # unrealized: mark=mid(1.00,1.20)=1.10, buyback=110, upnl=200-1-110=89
    assert Decimal(data["unrealized_pnl"]) == Decimal("89")


async def test_dashboard_monthly_income(db: AsyncSession, client, user):
    """
    Two PREMIUM_IN entries in different months:
      April 2026: $300
      June 2026:  $200
    """
    u2 = User(google_sub=f"metrics-mi-{_uid()}", email=f"mi2-{_uid()}@example.com", name="MI2")
    db.add(u2)
    await db.flush()

    pos1 = OptionPosition(
        user_id=u2.id, strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.CLOSED_EXPIRED, symbol="SPY",
        contracts=1, strike=Decimal("500"), expiration=date(2026, 4, 30),
        open_date=date(2026, 4, 1), premium_received=Decimal("300"),
        fees=Decimal("0"), assigned=False,
    )
    db.add(pos1)
    await db.flush()
    db.add(LedgerEntry(
        user_id=u2.id, position_id=pos1.id,
        entry_type=EntryType.PREMIUM_IN, amount=Decimal("300"),
        currency="USD", occurred_on=date(2026, 4, 1), memo="open",
    ))

    pos2 = OptionPosition(
        user_id=u2.id, strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.OPEN, symbol="SPY",
        contracts=1, strike=Decimal("500"), expiration=date(2026, 9, 19),
        open_date=date(2026, 6, 1), premium_received=Decimal("200"),
        fees=Decimal("0"), assigned=False,
    )
    db.add(pos2)
    await db.flush()
    db.add(LedgerEntry(
        user_id=u2.id, position_id=pos2.id,
        entry_type=EntryType.PREMIUM_IN, amount=Decimal("200"),
        currency="USD", occurred_on=date(2026, 6, 1), memo="open",
    ))
    await db.commit()

    # Override auth for u2
    from app.auth.jwt_utils import create_access_token
    cookies = {"access_token": create_access_token(u2.id)}

    resp = await client.get("/api/dashboard/monthly-income", cookies=cookies)
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 2
    assert rows[0]["year"] == 2026 and rows[0]["month"] == 4
    assert Decimal(rows[0]["total_premium"]) == Decimal("300")
    assert rows[1]["year"] == 2026 and rows[1]["month"] == 6
    assert Decimal(rows[1]["total_premium"]) == Decimal("200")


async def test_dashboard_pnl_curve(db: AsyncSession, client, user):
    """
    Ledger timeline:
      2026-04-01: PREMIUM_IN  +300
      2026-04-15: BUYBACK_OUT -50   (bought back)
      2026-04-15: FEE         -1
      2026-06-01: PREMIUM_IN  +200

    Cumulative P&L:
      2026-04-01:  +300
      2026-04-15:  +300 - 50 - 1 = +249
      2026-06-01:  +249 + 200 = +449
    """
    u3 = User(google_sub=f"metrics-pnl-{_uid()}", email=f"pnl3-{_uid()}@example.com", name="PNL3")
    db.add(u3)
    await db.flush()

    pos1 = OptionPosition(
        user_id=u3.id, strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.CLOSED_BOUGHT_BACK, symbol="QQQ",
        contracts=1, strike=Decimal("400"), expiration=date(2026, 4, 30),
        open_date=date(2026, 4, 1), close_date=date(2026, 4, 15),
        close_cost=Decimal("50"), premium_received=Decimal("300"),
        fees=Decimal("1"), assigned=False,
    )
    db.add(pos1)
    await db.flush()

    db.add(LedgerEntry(
        user_id=u3.id, position_id=pos1.id,
        entry_type=EntryType.PREMIUM_IN, amount=Decimal("300"),
        currency="USD", occurred_on=date(2026, 4, 1), memo="open",
    ))
    db.add(LedgerEntry(
        user_id=u3.id, position_id=pos1.id,
        entry_type=EntryType.BUYBACK_OUT, amount=Decimal("50"),
        currency="USD", occurred_on=date(2026, 4, 15), memo="btc",
    ))
    db.add(LedgerEntry(
        user_id=u3.id, position_id=pos1.id,
        entry_type=EntryType.FEE, amount=Decimal("1"),
        currency="USD", occurred_on=date(2026, 4, 15), memo="btc fee",
    ))

    pos2 = OptionPosition(
        user_id=u3.id, strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.OPEN, symbol="QQQ",
        contracts=1, strike=Decimal("400"), expiration=date(2026, 9, 19),
        open_date=date(2026, 6, 1), premium_received=Decimal("200"),
        fees=Decimal("0"), assigned=False,
    )
    db.add(pos2)
    await db.flush()

    db.add(LedgerEntry(
        user_id=u3.id, position_id=pos2.id,
        entry_type=EntryType.PREMIUM_IN, amount=Decimal("200"),
        currency="USD", occurred_on=date(2026, 6, 1), memo="open",
    ))
    await db.commit()

    from app.auth.jwt_utils import create_access_token
    cookies = {"access_token": create_access_token(u3.id)}

    resp = await client.get("/api/dashboard/pnl-curve", cookies=cookies)
    assert resp.status_code == 200
    curve = resp.json()

    assert len(curve) == 3
    assert curve[0]["date"] == "2026-04-01"
    assert Decimal(curve[0]["cumulative_pnl"]) == Decimal("300")
    assert curve[1]["date"] == "2026-04-15"
    assert Decimal(curve[1]["cumulative_pnl"]) == Decimal("249")
    assert curve[2]["date"] == "2026-06-01"
    assert Decimal(curve[2]["cumulative_pnl"]) == Decimal("449")


async def test_dashboard_win_rate_mixed(db: AsyncSession, client, user):
    """
    Two closed positions: one win (expired worthless, net=+97), one loss (btc at a loss, net=-5).
    win_rate = 1/2 × 100 = 50.00
    """
    u4 = User(google_sub=f"metrics-wr-{_uid()}", email=f"wr4-{_uid()}@example.com", name="WR4")
    db.add(u4)
    await db.flush()

    # Winner: CSP expired worthless, premium=100, fees=3 → net = +97
    win = OptionPosition(
        user_id=u4.id, strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.CLOSED_EXPIRED, symbol="TSLA",
        contracts=1, strike=Decimal("200"), expiration=date(2026, 4, 30),
        open_date=date(2026, 4, 1), close_date=date(2026, 4, 30),
        premium_received=Decimal("100"), fees=Decimal("3"), assigned=False,
    )
    db.add(win)
    await db.flush()
    db.add(LedgerEntry(
        user_id=u4.id, position_id=win.id,
        entry_type=EntryType.PREMIUM_IN, amount=Decimal("100"),
        currency="USD", occurred_on=date(2026, 4, 1), memo="open",
    ))
    db.add(LedgerEntry(
        user_id=u4.id, position_id=win.id,
        entry_type=EntryType.FEE, amount=Decimal("3"),
        currency="USD", occurred_on=date(2026, 4, 1), memo="fee",
    ))

    # Loser: CC bought back at a loss, premium=50, fees=2, close_cost=80 → net = 50-2-80 = -32
    lose = OptionPosition(
        user_id=u4.id, strategy=Strategy.COVERED_CALL,
        status=PositionStatus.CLOSED_BOUGHT_BACK, symbol="TSLA",
        contracts=1, strike=Decimal("250"), expiration=date(2026, 5, 31),
        open_date=date(2026, 5, 1), close_date=date(2026, 5, 15),
        close_cost=Decimal("80"), premium_received=Decimal("50"),
        fees=Decimal("2"), assigned=False,
    )
    db.add(lose)
    await db.flush()
    db.add(LedgerEntry(
        user_id=u4.id, position_id=lose.id,
        entry_type=EntryType.PREMIUM_IN, amount=Decimal("50"),
        currency="USD", occurred_on=date(2026, 5, 1), memo="open",
    ))
    db.add(LedgerEntry(
        user_id=u4.id, position_id=lose.id,
        entry_type=EntryType.BUYBACK_OUT, amount=Decimal("80"),
        currency="USD", occurred_on=date(2026, 5, 15), memo="btc",
    ))
    db.add(LedgerEntry(
        user_id=u4.id, position_id=lose.id,
        entry_type=EntryType.FEE, amount=Decimal("2"),
        currency="USD", occurred_on=date(2026, 5, 1), memo="fee",
    ))
    await db.commit()

    from app.auth.jwt_utils import create_access_token
    cookies = {"access_token": create_access_token(u4.id)}
    resp = await client.get("/api/dashboard/kpis", cookies=cookies)
    assert resp.status_code == 200
    data = resp.json()

    # realized = +97 + (-32) = 65
    assert Decimal(data["realized_pnl"]) == Decimal("65")
    assert Decimal(data["win_rate"]) == Decimal("50.00")


async def test_dashboard_requires_auth(client):
    """Unauthenticated requests return 401."""
    paths = ["/api/dashboard/kpis", "/api/dashboard/monthly-income", "/api/dashboard/pnl-curve"]
    for path in paths:
        resp = await client.get(path)
        assert resp.status_code == 401
