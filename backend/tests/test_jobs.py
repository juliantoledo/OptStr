"""Phase 9 — APScheduler job unit tests.

Job functions (sweep_expired, refresh_open_symbols) are called directly with
an injected AsyncSession and, where needed, a mocked MarketDataProvider.
No scheduler clock or real APScheduler instance is involved.
"""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401
from app.auth.jwt_utils import create_access_token
from app.db import get_db
from app.jobs.expiration_sweep import sweep_expired
from app.jobs.quote_refresh import refresh_open_symbols
from app.main import app
from app.models.notification import NotificationType, UserNotification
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
    u = User(google_sub=f"jobs-{uid}", email=f"jobs-{uid}@example.com", name="Jobs User")
    db.add(u)
    await db.flush()
    return u


def _open_pos(
    user_id: int,
    symbol: str = "AAPL",
    expiration: date = date(2026, 5, 1),
    strategy: Strategy = Strategy.CASH_SECURED_PUT,
) -> OptionPosition:
    return OptionPosition(
        user_id=user_id,
        strategy=strategy,
        status=PositionStatus.OPEN,
        symbol=symbol,
        contracts=1,
        strike=Decimal("150"),
        expiration=expiration,
        open_date=date(2026, 4, 1),
        premium_received=Decimal("200"),
        fees=Decimal("1"),
        assigned=False,
    )


# ── fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def client(db: AsyncSession):
    async def _db():
        yield db

    def _no_market():
        raise RuntimeError("market not expected in notification tests")

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_market_provider] = _no_market
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


# ── expiration sweep ──────────────────────────────────────────────────────────


async def test_sweep_flags_expired_open_position(db: AsyncSession) -> None:
    """
    OPEN position with expiration=2026-05-01.
    Running sweep with today=2026-06-01 (past expiry) must:
      - set status → NEEDS_REVIEW
      - create 1 UserNotification
    """
    u = await _make_user(db)
    pos = _open_pos(u.id, expiration=date(2026, 5, 1))
    db.add(pos)
    await db.commit()

    flagged, notifs = await sweep_expired(db, today=date(2026, 6, 1))

    assert flagged == 1
    assert notifs == 1

    await db.refresh(pos)
    assert pos.status == PositionStatus.NEEDS_REVIEW

    result = await db.execute(
        select(UserNotification).where(UserNotification.user_id == u.id)
    )
    notif = result.scalar_one()
    assert notif.notification_type == NotificationType.EXPIRY_REVIEW
    assert notif.position_id == pos.id
    assert notif.read_at is None
    assert "AAPL" in notif.message
    assert "2026-05-01" in notif.message


async def test_sweep_skips_future_expiry(db: AsyncSession) -> None:
    """OPEN position expiring in the future must not be touched."""
    u = await _make_user(db)
    pos = _open_pos(u.id, expiration=date(2026, 9, 19))
    db.add(pos)
    await db.commit()

    flagged, _ = await sweep_expired(db, today=date(2026, 6, 1))

    assert flagged == 0
    await db.refresh(pos)
    assert pos.status == PositionStatus.OPEN


async def test_sweep_skips_same_day_expiry(db: AsyncSession) -> None:
    """Expiration == today is NOT past-expiry (strictly less-than rule)."""
    u = await _make_user(db)
    pos = _open_pos(u.id, expiration=date(2026, 6, 1))
    db.add(pos)
    await db.commit()

    flagged, _ = await sweep_expired(db, today=date(2026, 6, 1))

    assert flagged == 0


async def test_sweep_skips_already_terminal_positions(db: AsyncSession) -> None:
    """CLOSED_EXPIRED positions must not be re-flagged."""
    u = await _make_user(db)
    pos = _open_pos(u.id, expiration=date(2026, 5, 1))
    pos.status = PositionStatus.CLOSED_EXPIRED
    db.add(pos)
    await db.commit()

    flagged, _ = await sweep_expired(db, today=date(2026, 6, 1))

    assert flagged == 0


async def test_sweep_multiple_positions_mixed(db: AsyncSession) -> None:
    """Two OPEN positions: one past expiry, one future. Only the past one gets flagged."""
    u = await _make_user(db)
    expired = _open_pos(u.id, symbol="AAPL", expiration=date(2026, 4, 18))
    future = _open_pos(u.id, symbol="MSFT", expiration=date(2026, 9, 19))
    db.add(expired)
    db.add(future)
    await db.commit()

    flagged, _ = await sweep_expired(db, today=date(2026, 6, 1))

    assert flagged == 1
    await db.refresh(expired)
    await db.refresh(future)
    assert expired.status == PositionStatus.NEEDS_REVIEW
    assert future.status == PositionStatus.OPEN


async def test_sweep_user_isolation(db: AsyncSession) -> None:
    """Sweep must only touch positions belonging to their respective users (all users)."""
    u1 = await _make_user(db)
    u2 = await _make_user(db)
    pos1 = _open_pos(u1.id, expiration=date(2026, 5, 1))
    pos2 = _open_pos(u2.id, expiration=date(2026, 5, 1))
    db.add(pos1)
    db.add(pos2)
    await db.commit()

    flagged, notifs = await sweep_expired(db, today=date(2026, 6, 1))

    assert flagged == 2
    assert notifs == 2
    # Each user gets their own notification
    for uid in (u1.id, u2.id):
        r = await db.execute(
            select(UserNotification).where(UserNotification.user_id == uid)
        )
        assert r.scalar_one() is not None


async def test_sweep_default_today(db: AsyncSession) -> None:
    """Calling sweep without today= uses date.today(); a far-future position must stay OPEN."""
    u = await _make_user(db)
    # 2099 expiry will never be past any real today
    pos = _open_pos(u.id, expiration=date(2099, 1, 1))
    db.add(pos)
    await db.commit()

    await sweep_expired(db)  # no today= param

    await db.refresh(pos)
    # Our specific position must not have been flagged
    assert pos.status == PositionStatus.OPEN


# ── quote refresh ─────────────────────────────────────────────────────────────


async def test_refresh_updates_snapshot_for_open_symbol(db: AsyncSession) -> None:
    """
    One OPEN position for a unique symbol.
    Mock provider returns a quote; verify refresh is called for that symbol.
    Uses a test-local symbol to avoid collision with leftover data from sweep tests.
    """
    u = await _make_user(db)
    uid = _uid()
    sym = f"RF{uid[:6].upper()}"  # unique symbol, e.g. "RF1A2B3C"
    pos = _open_pos(u.id, symbol=sym)
    db.add(pos)
    await db.commit()

    called: list[str] = []

    async def _mock_quote(symbol: str):
        called.append(symbol)
        return SimpleNamespace(symbol=symbol, price=Decimal("183.50"), delayed=True)

    mock_provider = SimpleNamespace(get_quote=_mock_quote)

    count = await refresh_open_symbols(db, mock_provider)  # type: ignore[arg-type]

    assert count >= 1
    assert sym in called  # our symbol was refreshed


async def test_refresh_skips_closed_positions(db: AsyncSession) -> None:
    """A symbol with only a CLOSED_EXPIRED position must not be refreshed."""
    u = await _make_user(db)
    uid = _uid()
    sym = f"CL{uid[:6].upper()}"  # unique symbol with no open positions anywhere
    pos = _open_pos(u.id, symbol=sym)
    pos.status = PositionStatus.CLOSED_EXPIRED
    db.add(pos)
    await db.commit()

    called: list[str] = []

    async def _mock_quote(symbol: str):
        called.append(symbol)

    mock_provider = SimpleNamespace(get_quote=_mock_quote)
    await refresh_open_symbols(db, mock_provider)  # type: ignore[arg-type]

    assert sym not in called


async def test_refresh_deduplicates_symbols(db: AsyncSession) -> None:
    """Two OPEN positions for the same symbol → only one refresh call for that symbol."""
    u = await _make_user(db)
    uid = _uid()
    sym = f"DD{uid[:6].upper()}"  # unique symbol
    db.add(_open_pos(u.id, symbol=sym, expiration=date(2026, 9, 19)))
    db.add(_open_pos(u.id, symbol=sym, expiration=date(2026, 12, 19)))
    await db.commit()

    call_counts: dict[str, int] = {}

    async def _mock_quote(symbol: str):
        call_counts[symbol] = call_counts.get(symbol, 0) + 1

    mock_provider = SimpleNamespace(get_quote=_mock_quote)
    await refresh_open_symbols(db, mock_provider)  # type: ignore[arg-type]

    assert call_counts.get(sym, 0) == 1  # exactly one call for our dedup symbol


async def test_refresh_continues_after_failure(db: AsyncSession) -> None:
    """If one symbol's refresh throws, the rest still succeed."""
    u = await _make_user(db)
    uid = _uid()
    bad_sym = f"BAD{uid[:4].upper()}"
    good_sym = f"GD{uid[:5].upper()}"
    db.add(_open_pos(u.id, symbol=bad_sym, expiration=date(2026, 9, 19)))
    db.add(_open_pos(u.id, symbol=good_sym, expiration=date(2026, 9, 19)))
    await db.commit()

    succeeded: list[str] = []
    failed: list[str] = []

    async def _side_effect(symbol: str):
        if symbol == bad_sym:
            failed.append(symbol)
            raise ValueError("yfinance exploded")
        succeeded.append(symbol)
        return SimpleNamespace(symbol=symbol, price=Decimal("100"))

    mock_provider = SimpleNamespace(get_quote=_side_effect)
    await refresh_open_symbols(db, mock_provider)  # type: ignore[arg-type]

    assert bad_sym in failed
    assert good_sym in succeeded


# ── notifications API ─────────────────────────────────────────────────────────


async def test_notifications_empty(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    await db.commit()

    async with client as c:
        resp = await c.get("/api/notifications", cookies=_auth(u))
    assert resp.status_code == 200
    assert resp.json() == []


async def test_notifications_returns_unread(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    pos = _open_pos(u.id, expiration=date(2026, 5, 1))
    db.add(pos)
    await db.flush()

    db.add(
        UserNotification(
            user_id=u.id,
            notification_type=NotificationType.EXPIRY_REVIEW,
            message="AAPL CSP $150 expiry 2026-05-01 — please confirm outcome",
            position_id=pos.id,
        )
    )
    await db.commit()

    async with client as c:
        resp = await c.get("/api/notifications", cookies=_auth(u))
    data = resp.json()
    assert len(data) == 1
    assert data[0]["notification_type"] == "EXPIRY_REVIEW"
    assert data[0]["read_at"] is None


async def test_notifications_unread_only_filter(
    client: AsyncClient, db: AsyncSession
) -> None:
    u = await _make_user(db)
    pos = _open_pos(u.id, expiration=date(2026, 5, 1))
    db.add(pos)
    await db.flush()

    db.add(
        UserNotification(
            user_id=u.id,
            notification_type=NotificationType.EXPIRY_REVIEW,
            message="unread",
            position_id=pos.id,
        )
    )
    db.add(
        UserNotification(
            user_id=u.id,
            notification_type=NotificationType.EXPIRY_REVIEW,
            message="already read",
            position_id=pos.id,
            read_at=datetime.now(timezone.utc),
        )
    )
    await db.commit()

    async with client as c:
        resp = await c.get("/api/notifications?unread_only=true", cookies=_auth(u))
    data = resp.json()
    assert len(data) == 1
    assert data[0]["message"] == "unread"


async def test_notifications_mark_read(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    notif = UserNotification(
        user_id=u.id,
        notification_type=NotificationType.EXPIRY_REVIEW,
        message="test",
        position_id=None,
    )
    db.add(notif)
    await db.commit()
    await db.refresh(notif)

    async with client as c:
        resp = await c.patch(f"/api/notifications/{notif.id}/read", cookies=_auth(u))
    assert resp.status_code == 200
    data = resp.json()
    assert data["read_at"] is not None


async def test_notifications_mark_all_read(client: AsyncClient, db: AsyncSession) -> None:
    u = await _make_user(db)
    for _ in range(3):
        db.add(
            UserNotification(
                user_id=u.id,
                notification_type=NotificationType.EXPIRY_REVIEW,
                message="msg",
            )
        )
    await db.commit()

    async with client as c:
        resp = await c.post("/api/notifications/read-all", cookies=_auth(u))
        assert resp.status_code == 204
        resp2 = await c.get("/api/notifications?unread_only=true", cookies=_auth(u))
    assert resp2.json() == []


async def test_notifications_user_isolation(
    client: AsyncClient, db: AsyncSession
) -> None:
    u1 = await _make_user(db)
    u2 = await _make_user(db)
    db.add(
        UserNotification(
            user_id=u2.id,
            notification_type=NotificationType.EXPIRY_REVIEW,
            message="other user",
        )
    )
    await db.commit()

    async with client as c:
        resp = await c.get("/api/notifications", cookies=_auth(u1))
    assert resp.json() == []


async def test_notifications_mark_read_wrong_user_404(
    client: AsyncClient, db: AsyncSession
) -> None:
    u1 = await _make_user(db)
    u2 = await _make_user(db)
    notif = UserNotification(
        user_id=u2.id,
        notification_type=NotificationType.EXPIRY_REVIEW,
        message="u2 owns this",
    )
    db.add(notif)
    await db.commit()
    await db.refresh(notif)

    async with client as c:
        resp = await c.patch(f"/api/notifications/{notif.id}/read", cookies=_auth(u1))
    assert resp.status_code == 404


async def test_end_to_end_sweep_then_api(client: AsyncClient, db: AsyncSession) -> None:
    """Full flow: sweep flags a position → the owning user's API returns the notification."""
    u = await _make_user(db)
    pos = _open_pos(u.id, expiration=date(2026, 5, 1))
    db.add(pos)
    await db.commit()

    # flagged may be > 1 due to leftover OPEN positions from earlier tests;
    # we only care that OUR position was flagged.
    await sweep_expired(db, today=date(2026, 6, 1))
    await db.refresh(pos)
    assert pos.status == PositionStatus.NEEDS_REVIEW

    async with client as c:
        resp = await c.get("/api/notifications", cookies=_auth(u))
    data = resp.json()
    # Our user should have exactly one notification pointing at our position
    our_notifs = [n for n in data if n["position_id"] == pos.id]
    assert len(our_notifs) == 1
    assert our_notifs[0]["notification_type"] == "EXPIRY_REVIEW"
