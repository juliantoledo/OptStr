"""Phase 11 — user settings endpoints."""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401
from app.auth.jwt_utils import create_access_token
from app.db import get_db
from app.main import app
from app.models.user import User

# ── helpers ───────────────────────────────────────────────────────────────────


def _uid() -> str:
    return uuid.uuid4().hex[:12]


def _auth(user: User) -> dict:
    return {"access_token": create_access_token(user.id)}


async def _make_user(db: AsyncSession) -> User:
    uid = _uid()
    u = User(
        google_sub=f"stg-{uid}",
        email=f"stg-{uid}@example.com",
        name="Settings User",
        created_at=datetime.now(timezone.utc),
    )
    db.add(u)
    await db.flush()
    return u


def _client(db: AsyncSession) -> AsyncClient:
    app.dependency_overrides[get_db] = lambda: db
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


# ── tests ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_settings_returns_defaults(db: AsyncSession):
    u = await _make_user(db)
    async with _client(db) as c:
        resp = await c.get("/api/settings", cookies=_auth(u))
    assert resp.status_code == 200
    data = resp.json()
    assert Decimal(data["default_fee_per_contract"]) == Decimal("0.65")
    assert data["display_currency"] == "USD"


@pytest.mark.asyncio
async def test_get_settings_idempotent(db: AsyncSession):
    u = await _make_user(db)
    async with _client(db) as c:
        r1 = await c.get("/api/settings", cookies=_auth(u))
        r2 = await c.get("/api/settings", cookies=_auth(u))
    assert r1.json() == r2.json()


@pytest.mark.asyncio
async def test_update_settings_fee(db: AsyncSession):
    u = await _make_user(db)
    async with _client(db) as c:
        resp = await c.put(
            "/api/settings",
            json={"default_fee_per_contract": "1.25"},
            cookies=_auth(u),
        )
    assert resp.status_code == 200
    assert Decimal(resp.json()["default_fee_per_contract"]) == Decimal("1.25")


@pytest.mark.asyncio
async def test_update_settings_currency(db: AsyncSession):
    u = await _make_user(db)
    async with _client(db) as c:
        resp = await c.put(
            "/api/settings",
            json={"display_currency": "gbp"},
            cookies=_auth(u),
        )
    assert resp.status_code == 200
    assert resp.json()["display_currency"] == "GBP"


@pytest.mark.asyncio
async def test_update_settings_partial(db: AsyncSession):
    u = await _make_user(db)
    async with _client(db) as c:
        # First set both
        await c.put(
            "/api/settings",
            json={"default_fee_per_contract": "2.00", "display_currency": "EUR"},
            cookies=_auth(u),
        )
        # Update only fee — currency must be preserved
        resp = await c.put(
            "/api/settings",
            json={"default_fee_per_contract": "0.50"},
            cookies=_auth(u),
        )
    assert resp.status_code == 200
    data = resp.json()
    assert Decimal(data["default_fee_per_contract"]) == Decimal("0.50")
    assert data["display_currency"] == "EUR"


@pytest.mark.asyncio
async def test_settings_persist_after_get(db: AsyncSession):
    u = await _make_user(db)
    async with _client(db) as c:
        await c.put(
            "/api/settings",
            json={"default_fee_per_contract": "3.00", "display_currency": "CAD"},
            cookies=_auth(u),
        )
        resp = await c.get("/api/settings", cookies=_auth(u))
    data = resp.json()
    assert Decimal(data["default_fee_per_contract"]) == Decimal("3.00")
    assert data["display_currency"] == "CAD"


@pytest.mark.asyncio
async def test_settings_user_isolation(db: AsyncSession):
    u1 = await _make_user(db)
    u2 = await _make_user(db)
    async with _client(db) as c:
        await c.put(
            "/api/settings",
            json={"default_fee_per_contract": "9.99", "display_currency": "JPY"},
            cookies=_auth(u1),
        )
        resp2 = await c.get("/api/settings", cookies=_auth(u2))
    data2 = resp2.json()
    # User 2 should still see defaults
    assert Decimal(data2["default_fee_per_contract"]) == Decimal("0.65")
    assert data2["display_currency"] == "USD"


@pytest.mark.asyncio
async def test_settings_requires_auth(db: AsyncSession):
    async with _client(db) as c:
        resp = await c.get("/api/settings")
    assert resp.status_code == 401
