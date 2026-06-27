# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Read this file and `PROJECT_PLAN.md` at the start of every session. Reference plan sections by number (e.g. "§4 data model"). The phase-by-phase kickoff prompts are in `PROJECT_PLAN.md §6` — `PHASE_0_KICKOFF.md` has the expanded prompt for the very first session.

## What this project is
OptStr is a self-hosted, multi-user web dashboard for tracking **covered calls (CC)** and **cash-secured puts (CSP)**. It tracks owned stocks, cash reserved for puts, every option operation through its lifecycle, live market/option data (via yfinance for v1), and a full P&L ledger. See `PROJECT_PLAN.md` for the complete spec.

## Current phase
**Pre-Phase 0** — no code exists yet. See `PHASE_0_KICKOFF.md` to start the first session.

Update this line when a phase completes: `Phase N complete — branch phase-N merged`.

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

# Backend
cd backend && pytest                          # all tests
cd backend && pytest tests/test_health.py    # single file
cd backend && pytest -k "test_name"          # filter by name
cd backend && ruff check .                   # lint (add ruff to pyproject.toml)
cd backend && mypy app/                      # type check

# Migrations
cd backend && alembic upgrade head
cd backend && alembic revision --autogenerate -m "describe change"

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
- Enums match §4 exactly (`strategy`, `status`, `entry_type`).
- yfinance calls go through caching (`market_snapshots` with `fetched_at` + TTL). **Mock yfinance in unit tests**; only a couple of integration tests hit the live API.
- Greeks/IV from yfinance may be missing — treat delta as a *risk proxy*, fall back to moneyness, and label data as delayed.
- All settings come from `config.py` via env vars; never hardcode connection strings or secrets.

## Definition of done for a phase
- Code implements the phase's deliverables in PROJECT_PLAN.md §6.
- The phase's **Verify** step passes; show the output.
- New/changed behavior is covered by tests and the suite is green.
- Schema changes have an Alembic migration.
- Commit on a feature branch; run `/security-review` before merging auth (Phase 2) and deploy (Phase 10) work.
- Update the "Current phase" line above.

## Disclaimer
OptStr is a tracking/information tool, not investment advice. It never executes trades or moves money. yfinance data is delayed and provided as-is.
