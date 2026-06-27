"""Phase 2 auth tests — JWT, 401s, and cross-user isolation."""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401 — registers all models with metadata
from app.auth.jwt_utils import create_access_token
from app.db import get_db
from app.main import app
from app.models import OptionPosition, User
from app.models.position import PositionStatus, Strategy

# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def client(db: AsyncSession):
    """HTTP test client wired to the test DB session."""

    async def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)  # type: ignore[arg-type]
    return AsyncClient(transport=transport, base_url="http://test")


# ── Helpers ───────────────────────────────────────────────────────────────────


async def _make_user(db: AsyncSession, suffix: str) -> User:
    user = User(
        google_sub=f"auth_sub_{suffix}",
        email=f"auth_{suffix}@test.com",
        name=f"Auth User {suffix}",
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await db.flush()
    return user


# ── Public endpoint ───────────────────────────────────────────────────────────


async def test_health_no_auth_required(client: AsyncClient) -> None:
    async with client as c:
        resp = await c.get("/api/health")
    assert resp.status_code == 200


# ── Unauthenticated → 401 ─────────────────────────────────────────────────────


async def test_me_unauthenticated(client: AsyncClient) -> None:
    async with client as c:
        resp = await c.get("/api/auth/me")
    assert resp.status_code == 401


async def test_positions_unauthenticated(client: AsyncClient) -> None:
    async with client as c:
        resp = await c.get("/api/positions")
    assert resp.status_code == 401


# ── Valid JWT ─────────────────────────────────────────────────────────────────


async def test_me_with_valid_token(client: AsyncClient, db: AsyncSession) -> None:
    user = await _make_user(db, "me1")
    await db.commit()

    token = create_access_token(user.id)
    async with client as c:
        resp = await c.get("/api/auth/me", cookies={"access_token": token})
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "auth_me1@test.com"
    assert data["id"] == user.id


async def test_me_with_tampered_token(client: AsyncClient) -> None:
    async with client as c:
        resp = await c.get("/api/auth/me", cookies={"access_token": "bad.token.here"})
    assert resp.status_code == 401


async def test_me_with_nonexistent_user_id(client: AsyncClient) -> None:
    """JWT for a user that doesn't exist in DB returns 401."""
    token = create_access_token(user_id=999999)
    async with client as c:
        resp = await c.get("/api/auth/me", cookies={"access_token": token})
    assert resp.status_code == 401


# ── Cross-user isolation ──────────────────────────────────────────────────────


async def test_cross_user_isolation(client: AsyncClient, db: AsyncSession) -> None:
    """User A's JWT must not expose User B's positions."""
    user_a = await _make_user(db, "iso_a")
    user_b = await _make_user(db, "iso_b")
    await db.flush()

    pos_b = OptionPosition(
        user_id=user_b.id,
        strategy=Strategy.COVERED_CALL,
        status=PositionStatus.OPEN,
        symbol="MSFT",
        contracts=2,
        strike=Decimal("420.00"),
        expiration=date(2026, 9, 19),
        open_date=date(2026, 6, 27),
        premium_received=Decimal("800.00"),
        fees=Decimal("2.60"),
    )
    db.add(pos_b)
    await db.commit()

    token_a = create_access_token(user_a.id)
    async with client as c:
        resp = await c.get("/api/positions", cookies={"access_token": token_a})

    assert resp.status_code == 200
    positions = resp.json()
    # User A has no positions — must not see user B's MSFT CC
    assert positions == []
    assert not any(p["symbol"] == "MSFT" for p in positions)


async def test_own_positions_visible(client: AsyncClient, db: AsyncSession) -> None:
    """User sees their own positions and no one else's."""
    user_a = await _make_user(db, "own_a")
    user_b = await _make_user(db, "own_b")
    await db.flush()

    pos_a = OptionPosition(
        user_id=user_a.id,
        strategy=Strategy.CASH_SECURED_PUT,
        status=PositionStatus.OPEN,
        symbol="AAPL",
        contracts=1,
        strike=Decimal("175.00"),
        expiration=date(2026, 9, 19),
        open_date=date(2026, 6, 27),
        premium_received=Decimal("350.00"),
        fees=Decimal("1.30"),
    )
    pos_b = OptionPosition(
        user_id=user_b.id,
        strategy=Strategy.COVERED_CALL,
        status=PositionStatus.OPEN,
        symbol="NVDA",
        contracts=1,
        strike=Decimal("130.00"),
        expiration=date(2026, 9, 19),
        open_date=date(2026, 6, 27),
        premium_received=Decimal("250.00"),
        fees=Decimal("1.30"),
    )
    db.add(pos_a)
    db.add(pos_b)
    await db.commit()

    token_a = create_access_token(user_a.id)
    async with client as c:
        resp = await c.get("/api/positions", cookies={"access_token": token_a})

    assert resp.status_code == 200
    positions = resp.json()
    assert len(positions) == 1
    assert positions[0]["symbol"] == "AAPL"
    assert positions[0]["user_id"] == user_a.id
    assert not any(p["symbol"] == "NVDA" for p in positions)
