# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Read this file and `PROJECT_PLAN.md` at the start of every session. Reference plan sections by number (e.g. "§4 data model"). The phase-by-phase kickoff prompts are in `PROJECT_PLAN.md §6` — `PHASE_0_KICKOFF.md` has the expanded prompt for the very first session.

## What this project is
OptStr is a self-hosted, multi-user web dashboard for tracking **covered calls (CC)** and **cash-secured puts (CSP)**. It tracks owned stocks, cash reserved for puts, every option operation through its lifecycle, live market/option data (via yfinance for v1), and a full P&L ledger. See `PROJECT_PLAN.md` for the complete spec.

## Current phase
Phase 11 complete — outcome confirmation workflow, upcoming expirations, settings: `user_settings` table (default_fee_per_contract, display_currency), GET/PUT /api/settings, GET /api/dashboard/upcoming-expirations (≤7d / 8–30d buckets), NEEDS_REVIEW positions now resolve via existing lifecycle endpoints (pnl.py guards accept NEEDS_REVIEW), NeedsReviewPanel component with inline expire/assign/close forms, UpcomingExpirationsCard on Dashboard, Settings page, Settings nav link. 151 backend tests passing.

Next: define Phase 12 in PROJECT_PLAN.md or begin next feature work.

## Golden rules
1. **Build one phase at a time** (PROJECT_PLAN.md §6). Don't jump ahead; later phases depend on earlier ones.
2. **The ledger is immutable.** Never mutate or delete `ledger_entries`. Corrections are new `ADJUSTMENT` entries. All P&L derives from the ledger.
3. **Tests are the contract.** Every phase ships passing tests. P&L and metric math must have golden-value tests with hand-calculated expected results.
4. **Scope every query by `user_id`.** Multi-user isolation goes through one `get_current_user` dependency. Never return another user's data.
5. **Isolate market data behind the provider interface** (§3). Business logic talks to `MarketDataProvider`, never to yfinance directly.
6. **Don't store derived values.** DTE, annualized yield, return-on-capital, distance-to-strike, unrealized P&L are computed in `services/metrics.py`, not persisted.

## Tech stack (don't substitute without asking)
- Backend: **FastAPI** (Python 3.11+), **SQLAlchemy 2.0**, **Alembic**, **Pydantic v2**, **pydantic-settings**
- DB: **PostgreSQL** (SQLite only acceptable for the earliest throwaway prototype)
- Auth: **Google OAuth 2.0** via Authlib, JWT in an httpOnly cookie
- Market data: **yfinance** behind `MarketDataProvider`
- Jobs: **APScheduler**
- Frontend: **React + Vite + TypeScript**, **Tailwind**, **shadcn/ui**, **TanStack Query**
- Charts: **Recharts** (dashboards), **lightweight-charts** (price candles)
- Infra: **Docker + docker-compose**, **Caddy** reverse proxy/TLS
- Tests: **pytest** + **pytest-asyncio** (backend), **Vitest + Playwright** (frontend/e2e)

## Repo layout
Backend lives in `backend/app/`, frontend in `frontend/src/`. Key backend modules:
- `main.py` — FastAPI app creation, router registration, lifespan (scheduler start/stop)
- `config.py` — pydantic-settings `Settings` class; all env vars loaded here
- `db.py` — SQLAlchemy engine, `AsyncSession` factory, `get_db` dependency
- `models/` — SQLAlchemy ORM models
- `schemas/` — Pydantic request/response schemas
- `routers/` — auth, stocks, positions, dashboard, ledger endpoints
- `services/market/` — `MarketDataProvider` Protocol + `YFinanceProvider` impl
- `services/pnl.py` — lifecycle actions and ledger writes
- `services/metrics.py` — all derived metrics (DTE, yield, P&L); nothing persisted here
- `jobs/` — APScheduler tasks (quote refresh, expiration sweep)
- `auth/` — Google OAuth flow + JWT cookie helpers
- `alembic/` — migration scripts; run them before the app starts

## Commands
```bash
# Full stack
docker compose up

# Backend (use the venv — system Python lacks deps)
cd backend && .venv/bin/pytest               # all tests
cd backend && .venv/bin/pytest tests/test_health.py    # single file
cd backend && .venv/bin/pytest -k "test_name"          # filter by name
cd backend && .venv/bin/ruff check .         # lint
cd backend && .venv/bin/mypy app/            # type check

# Migrations (run from backend/, requires docker-compose db to be running)
cd backend && .venv/bin/alembic upgrade head
cd backend && .venv/bin/alembic revision --autogenerate -m "describe change"

# Frontend
cd frontend && npm run dev
cd frontend && npm run test                  # Vitest
cd frontend && npx playwright test           # e2e
cd frontend && npm run lint                  # ESLint
```

## Conventions
- Money: store as `numeric`/`Decimal`, never float. `premium_received`, `close_cost`, `fees` are stored as **totals**; display per-share when useful.
- 1 contract = 100 shares. Be explicit about per-share vs per-contract vs total everywhere.
- Dates: store `date` for expirations/open/close; `timestamptz` for audit timestamps.
- yfinance calls go through caching (`market_snapshots` with `fetched_at` + TTL). **Mock yfinance in unit tests**; only a couple of integration tests hit the live API.
- Greeks/IV from yfinance may be missing — treat delta as a *risk proxy*, fall back to moneyness, and label data as delayed.
- All settings come from `config.py` via env vars; never hardcode connection strings or secrets.

### Enums (must match exactly)
```python
strategy:   COVERED_CALL | CASH_SECURED_PUT
status:     OPEN | CLOSED_EXPIRED | CLOSED_BOUGHT_BACK | ASSIGNED | ROLLED
entry_type: PREMIUM_IN | BUYBACK_OUT | FEE | ASSIGNMENT | DIVIDEND | STOCK_PNL | ADJUSTMENT
```

### Lifecycle → ledger mapping
Each action in `services/pnl.py` writes specific `ledger_entries` and transitions `status`:

| Action | Ledger entries written | Status after |
|---|---|---|
| Open position | `PREMIUM_IN` (total premium), `FEE` | `OPEN` |
| Buy to close | `BUYBACK_OUT` (close_cost total), `FEE` | `CLOSED_BOUGHT_BACK` |
| Mark expired (worthless) | *(no new entries; premium already booked at open)* | `CLOSED_EXPIRED` |
| Mark assigned (CC) | `STOCK_PNL` (capital gain on called-away shares) | `ASSIGNED` |
| Mark assigned (CSP) | `ASSIGNMENT` (cash→shares; effective basis = strike − net premium) | `ASSIGNED` |
| Roll | Close leg: `BUYBACK_OUT` + `FEE`; open new: `PREMIUM_IN` + `FEE`; link via `rolled_to_id` | old → `ROLLED`, new → `OPEN` |

**Roll chain:** `option_positions.rolled_to_id` points from the closed leg to the new open leg. Follow the chain forward to see the full roll history for a position.

## Definition of done for a phase
- Code implements the phase's deliverables in PROJECT_PLAN.md §6.
- The phase's **Verify** step passes; show the output.
- New/changed behavior is covered by tests and the suite is green.
- Schema changes have an Alembic migration.
- Commit on a `phase-N` feature branch; run `/security-review` before merging auth (Phase 2) and deploy (Phase 10) work.
- Update the "Current phase" line above.

## Disclaimer
OptStr is a tracking/information tool, not investment advice. It never executes trades or moves money. yfinance data is delayed and provided as-is.
