"""Phase 11 — upcoming expirations endpoint."""
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401
from app.auth.jwt_utils import create_access_token
from app.db import get_db
from app.main import app
from app.models.position import OptionPosition, PositionStatus, Strategy
from app.models.user import User

# ── helpers ───────────────────────────────────────────────────────────────────

TODAY = date.today()


def _uid() -> str:
    return uuid.uuid4().hex[:12]


def _auth(user: User) -> dict:
    return {"access_token": create_access_token(user.id)}


async def _make_user(db: AsyncSession) -> User:
    uid = _uid()
    u = User(
        google_sub=f"upc-{uid}",
        email=f"upc-{uid}@example.com",
        name="Upcoming User",
        created_at=datetime.now(timezone.utc),
    )
    db.add(u)
    await db.flush()
    return u


def _pos(
    user_id: int,
    expiration: date,
    status: PositionStatus = PositionStatus.OPEN,
    symbol: str = "AAPL",
) -> OptionPosition:
    uid = _uid()
    return OptionPosition(
        user_id=user_id,
        strategy=Strategy.CASH_SECURED_PUT,
        status=status,
        symbol=f"{symbol}{uid[:4].upper()}",
        contracts=1,
        strike=Decimal("150.00"),
        expiration=expiration,
        open_date=TODAY - timedelta(days=30),
        premium_received=Decimal("200.00"),
        fees=Decimal("1.30"),
    )


def _client(db: AsyncSession) -> AsyncClient:
    app.dependency_overrides[get_db] = lambda: db
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


# ── tests ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_no_upcoming_when_empty(db: AsyncSession):
    u = await _make_user(db)
    async with _client(db) as c:
        resp = await c.get("/api/dashboard/upcoming-expirations", cookies=_auth(u))
    assert resp.status_code == 200
    data = resp.json()
    assert data["expires_soon"] == []
    assert data["expires_later"] == []


@pytest.mark.asyncio
async def test_position_in_soon_bucket(db: AsyncSession):
    u = await _make_user(db)
    pos = _pos(u.id, TODAY + timedelta(days=3))
    db.add(pos)
    await db.commit()

    async with _client(db) as c:
        resp = await c.get("/api/dashboard/upcoming-expirations", cookies=_auth(u))
    data = resp.json()
    ids = [p["id"] for p in data["expires_soon"]]
    assert pos.id in ids
    assert data["expires_later"] == [] or pos.id not in [p["id"] for p in data["expires_later"]]


@pytest.mark.asyncio
async def test_position_in_later_bucket(db: AsyncSession):
    u = await _make_user(db)
    pos = _pos(u.id, TODAY + timedelta(days=15))
    db.add(pos)
    await db.commit()

    async with _client(db) as c:
        resp = await c.get("/api/dashboard/upcoming-expirations", cookies=_auth(u))
    data = resp.json()
    ids = [p["id"] for p in data["expires_later"]]
    assert pos.id in ids


@pytest.mark.asyncio
async def test_position_beyond_window_excluded(db: AsyncSession):
    u = await _make_user(db)
    far = _pos(u.id, TODAY + timedelta(days=60))
    db.add(far)
    await db.commit()

    async with _client(db) as c:
        resp = await c.get("/api/dashboard/upcoming-expirations", cookies=_auth(u))
    data = resp.json()
    all_ids = [p["id"] for p in data["expires_soon"] + data["expires_later"]]
    assert far.id not in all_ids


@pytest.mark.asyncio
async def test_needs_review_flag_set(db: AsyncSession):
    u = await _make_user(db)
    pos = _pos(u.id, TODAY - timedelta(days=1), status=PositionStatus.NEEDS_REVIEW)
    db.add(pos)
    await db.commit()

    async with _client(db) as c:
        resp = await c.get("/api/dashboard/upcoming-expirations", cookies=_auth(u))
    data = resp.json()
    # Past expiry (DTE = -1) → excluded from window (DTE < 0 filtered out)
    all_ids = [p["id"] for p in data["expires_soon"] + data["expires_later"]]
    assert pos.id not in all_ids


@pytest.mark.asyncio
async def test_needs_review_today_expiry_included(db: AsyncSession):
    u = await _make_user(db)
    pos = _pos(u.id, TODAY, status=PositionStatus.NEEDS_REVIEW)
    db.add(pos)
    await db.commit()

    async with _client(db) as c:
        resp = await c.get("/api/dashboard/upcoming-expirations", cookies=_auth(u))
    data = resp.json()
    # DTE = 0 → expires_soon bucket
    ids = [p["id"] for p in data["expires_soon"]]
    assert pos.id in ids
    # needs_review flag is true
    match = next(p for p in data["expires_soon"] if p["id"] == pos.id)
    assert match["needs_review"] is True


@pytest.mark.asyncio
async def test_closed_positions_excluded(db: AsyncSession):
    u = await _make_user(db)
    closed = _pos(u.id, TODAY + timedelta(days=2), status=PositionStatus.CLOSED_EXPIRED)
    db.add(closed)
    await db.commit()

    async with _client(db) as c:
        resp = await c.get("/api/dashboard/upcoming-expirations", cookies=_auth(u))
    data = resp.json()
    all_ids = [p["id"] for p in data["expires_soon"] + data["expires_later"]]
    assert closed.id not in all_ids


@pytest.mark.asyncio
async def test_custom_look_ahead_days(db: AsyncSession):
    u = await _make_user(db)
    pos7 = _pos(u.id, TODAY + timedelta(days=7))
    pos15 = _pos(u.id, TODAY + timedelta(days=15))
    db.add(pos7)
    db.add(pos15)
    await db.commit()

    async with _client(db) as c:
        resp = await c.get(
            "/api/dashboard/upcoming-expirations?look_ahead_days=10",
            cookies=_auth(u),
        )
    data = resp.json()
    all_ids = [p["id"] for p in data["expires_soon"] + data["expires_later"]]
    assert pos7.id in all_ids
    assert pos15.id not in all_ids


@pytest.mark.asyncio
async def test_user_isolation(db: AsyncSession):
    u1 = await _make_user(db)
    u2 = await _make_user(db)
    pos = _pos(u1.id, TODAY + timedelta(days=3))
    db.add(pos)
    await db.commit()

    async with _client(db) as c:
        resp = await c.get("/api/dashboard/upcoming-expirations", cookies=_auth(u2))
    data = resp.json()
    all_ids = [p["id"] for p in data["expires_soon"] + data["expires_later"]]
    assert pos.id not in all_ids


@pytest.mark.asyncio
async def test_sorted_by_dte(db: AsyncSession):
    u = await _make_user(db)
    p5 = _pos(u.id, TODAY + timedelta(days=5))
    p2 = _pos(u.id, TODAY + timedelta(days=2))
    db.add(p5)
    db.add(p2)
    await db.commit()

    async with _client(db) as c:
        resp = await c.get("/api/dashboard/upcoming-expirations", cookies=_auth(u))
    data = resp.json()
    dtes = [p["dte"] for p in data["expires_soon"] if p["id"] in (p2.id, p5.id)]
    # Both are in expires_soon; DTE 2 must come before DTE 5
    assert dtes == sorted(dtes)
