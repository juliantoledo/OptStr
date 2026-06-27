# OptStr — Options Strategy Tracker
### Project Build Plan (Covered Calls & Cash-Secured Puts Dashboard)

**Author:** Julian Toledo
**Target environment:** Self-hosted on local Ubuntu server
**Build method:** Claude + Claude Code, phase by phase
**Last updated:** 2026-06-27

---

## 1. Vision & Scope

OptStr is a multi-user web dashboard that helps options sellers manage two income strategies:

- **Covered Calls (CC)** — selling call options against shares you already own.
- **Cash-Secured Puts (CSP)** — selling put options backed by cash, to get paid while waiting to buy a stock at a target price.

The dashboard tracks the underlying stocks, the open and closed option positions, live market/option data (initially via the `yfinance` API), and a full P&L ledger so each user can see realized and unrealized profit/loss over time. The system is multi-user from day one, using Google login, with each user's portfolio fully isolated.

### Primary goals
1. Track owned stocks and cash reserved for puts per user.
2. Track every CC and CSP operation through its full lifecycle (open → roll → expire/assign/buy-to-close).
3. Surface the data points an options seller actually needs to make decisions: strike, premium, days-to-expiration (DTE), annualized yield, delta, implied volatility, distance to strike, assignment risk.
4. Provide clear charts: price history with strikes overlaid, premium income over time, P&L curve, and per-position outcomes.
5. Keep a clean ledger so realized/unrealized P&L is always correct and auditable.

### Out of scope (for v1)
- Placing real trades / broker execution (read-only tracking; user enters trades manually or via import).
- Real-time streaming quotes (we poll on a schedule; yfinance is delayed data).
- Mobile native apps (responsive web is enough).

> **Disclaimer to bake into the app:** OptStr is a tracking and information tool, not investment advice. yfinance data is delayed and "as-is." This is for personal portfolio management only.

---

## 2. Tech Stack

Python full-stack was chosen because the options/market data layer (`yfinance`) is Python-native, and a single language keeps the self-hosted footprint small.

| Layer | Choice | Why |
|---|---|---|
| Backend API | **FastAPI** (Python 3.11+) | Async, fast, automatic OpenAPI docs, great for a data API. |
| ORM / DB access | **SQLAlchemy 2.0** + **Alembic** | Mature ORM, versioned migrations. |
| Database | **PostgreSQL** | Multi-user, reliable, good for the financial ledger. (SQLite acceptable for the very first prototype.) |
| Market data | **yfinance** | Free stock + options chain data. Abstracted behind a provider interface so other APIs can be added later. |
| Auth | **Google OAuth 2.0** (Authlib) + JWT session cookies | Multi-user login without managing passwords. |
| Background jobs | **APScheduler** (or Celery + Redis if it grows) | Scheduled price/option refresh, expiration processing. |
| Frontend | **React + Vite + TypeScript** | Component-based dashboard, strong charting ecosystem. |
| UI / styling | **Tailwind CSS** + **shadcn/ui** | Fast, clean, consistent components. |
| Charts | **Recharts** (primary), **lightweight-charts** for price candles | Price history, P&L curves, income bars. |
| State/data fetching | **TanStack Query** | Caching, refetching, loading states. |
| Containerization | **Docker + docker-compose** | Reproducible self-host on the Ubuntu server. |
| Reverse proxy / TLS | **Caddy** (or Nginx) | HTTPS via Let's Encrypt, single entry point. |
| Testing | **pytest** (backend), **Vitest + Playwright** (frontend/e2e) | Verification at every phase. |

### Repository layout
```
optstr/
├── docker-compose.yml
├── Caddyfile
├── .env.example
├── PROJECT_PLAN.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── models/            # SQLAlchemy models
│   │   ├── schemas/           # Pydantic schemas
│   │   ├── routers/           # auth, stocks, positions, dashboard, ledger
│   │   ├── services/
│   │   │   ├── market/        # provider interface + yfinance impl
│   │   │   ├── pnl.py         # P&L + lifecycle engine
│   │   │   └── metrics.py     # annualized yield, DTE, assignment risk
│   │   ├── jobs/              # APScheduler tasks
│   │   └── auth/              # Google OAuth + JWT
│   ├── alembic/
│   ├── tests/
│   └── pyproject.toml
└── frontend/
    ├── src/
    │   ├── pages/             # Dashboard, Positions, StockDetail, Ledger, Settings
    │   ├── components/        # cards, tables, charts
    │   ├── lib/               # api client, formatters
    │   └── hooks/
    ├── index.html
    └── package.json
```

---

## 3. System Architecture

```
                ┌────────────────────────────────────────────┐
                │              Ubuntu Server                  │
                │                                             │
  Browser ──TLS─┤  Caddy  ──►  React (static)                 │
                │     │                                       │
                │     └──►  FastAPI  ──►  PostgreSQL           │
                │              │                              │
                │              ├──► Market provider (yfinance)│
                │              └──► APScheduler (refresh jobs) │
                └────────────────────────────────────────────┘
```

- **Caddy** terminates TLS and serves the built React app + proxies `/api/*` to FastAPI.
- **FastAPI** handles auth, CRUD, the P&L engine, and metric computation.
- **PostgreSQL** stores users, stocks, positions, the ledger, and cached market snapshots.
- **APScheduler** refreshes quotes/option data on a schedule and runs the expiration/assignment sweep daily.
- **Market provider interface** isolates yfinance so a paid API (Tradier, Polygon, etc.) can be dropped in later without touching business logic.

### Market data provider abstraction
Define one interface so data sources are swappable:
```python
class MarketDataProvider(Protocol):
    def get_quote(self, symbol: str) -> Quote: ...
    def get_price_history(self, symbol: str, period: str, interval: str) -> list[Candle]: ...
    def get_option_expirations(self, symbol: str) -> list[date]: ...
    def get_option_chain(self, symbol: str, expiration: date) -> OptionChain: ...
```
`YFinanceProvider` implements it for v1. Cache responses in the DB (with a `fetched_at` timestamp) to stay within yfinance's informal rate limits and to keep the UI fast.

---

## 4. Data Model

Core tables (PostgreSQL via SQLAlchemy):

**users**
`id, google_sub, email, name, avatar_url, created_at, last_login`

**stocks** (a watchlist/holding entry, scoped to a user)
`id, user_id → users, symbol, shares_owned, avg_cost_basis, cash_reserved_for_puts, notes, created_at`

**option_positions** (one row per CC or CSP operation)
```
id
user_id          → users
stock_id         → stocks (nullable for a pure CSP on a non-held name)
strategy         enum: COVERED_CALL | CASH_SECURED_PUT
status           enum: OPEN | CLOSED_EXPIRED | CLOSED_BOUGHT_BACK | ASSIGNED | ROLLED
symbol
contracts        int           # 1 contract = 100 shares
strike           numeric
expiration       date
open_date        date
premium_received numeric        # per share or total — store total, display both
fees             numeric
close_date       date (nullable)
close_cost       numeric (nullable)   # buy-to-close debit, if any
assigned         bool
rolled_to_id     → option_positions (nullable, links a roll chain)
notes
```

**ledger_entries** (immutable audit log feeding P&L)
```
id, user_id, position_id (nullable), entry_type
   enum: PREMIUM_IN | BUYBACK_OUT | FEE | ASSIGNMENT | DIVIDEND | STOCK_PNL | ADJUSTMENT
amount, currency, occurred_on, created_at, memo
```

**market_snapshots** (cache)
`id, symbol, kind (QUOTE|OPTION|HISTORY), payload (jsonb), fetched_at`

### Derived/computed values (not stored — computed in `services/metrics.py`)
- **DTE** = expiration − today
- **Net premium** = premium_received − fees − close_cost
- **Return on capital** = net premium ÷ capital at risk
  - CC capital = shares × cost basis (or current price)
  - CSP capital = strike × 100 × contracts (the secured cash)
- **Annualized yield** = return on capital × (365 ÷ days_held)
- **Distance to strike** = (price − strike) ÷ price
- **Assignment risk proxy** = option delta (from chain) and/or moneyness
- **Unrealized P&L** on open positions using current option mark

---

## 5. Feature Specification

### 5.1 Dashboard (home)
Per-user summary across all positions:
- KPI cards: total premium collected (MTD / YTD / all-time), realized P&L, unrealized P&L, open positions count, capital deployed, average annualized yield, win rate (% expired worthless / closed for profit).
- **Income chart** — bar chart of premium collected per month.
- **P&L curve** — cumulative realized P&L line over time.
- **Open positions table** — sortable by DTE, annualized yield, assignment risk; color-coded rows (ITM/near-the-money = warning).
- **Upcoming expirations** — next 7/30 days with action hints (let expire / roll / risk of assignment).

### 5.2 Covered Calls view
For each owned stock with calls written: shares owned, calls sold (contracts), strike vs current price, premium, DTE, annualized yield, breakeven, "called-away" P&L if assigned (capital gain on shares + premium). Overlay strikes on the price chart.

### 5.3 Cash-Secured Puts view
For each CSP: strike, cash secured, premium, DTE, annualized yield, effective buy price if assigned (strike − premium), distance to strike, probability-ITM proxy (delta). Highlights puts likely to be assigned so the user can plan cash.

### 5.4 Stock detail page
- Candlestick price history (selectable 1M/3M/6M/1Y) with **strike lines overlaid** for that stock's open positions.
- Live quote, day change, 52-week range, IV/HV if available.
- Options chain explorer for a chosen expiration — pick a strike to **model** a new CC/CSP (shows premium, yield, breakeven) before logging it.
- This stock's position history and per-name P&L.

### 5.5 Position lifecycle management
Log an operation, then manage it: **Roll** (close + open new, linked via `rolled_to_id`), **Buy to close**, **Mark expired**, **Mark assigned** (auto-creates the share/cash movement in the ledger). The daily job auto-flags positions whose expiration has passed and prompts the user to confirm the outcome.

### 5.6 Ledger / P&L report
Full chronological ledger, filterable by stock/strategy/date. Export to CSV/Excel. Realized vs unrealized split. Tax-friendly grouping by year.

### 5.7 Multi-user & auth
Google OAuth login; every query scoped by `user_id`; no user can see another's data. Settings page for default fee assumptions, base currency, and refresh frequency.

---

## 6. Phased Build Roadmap

Each phase is a self-contained Claude Code session: a clear goal, deliverables, a verification step, and a ready-to-paste kickoff prompt. Build in order — later phases depend on earlier ones.

### Phase 0 — Foundation & scaffolding
**Goal:** Repo, tooling, Docker, empty FastAPI + React talking to each other.
**Deliverables:** repo layout above, `docker-compose.yml` (api, db, frontend, caddy), `.env.example`, health-check endpoint, React app hitting `/api/health`.
**Verify:** `docker compose up` serves the React page and a green health check; `pytest` runs (one trivial test passing).

> **Claude Code prompt:**
> "Scaffold a FastAPI + React (Vite + TS + Tailwind) monorepo named optstr per the layout in PROJECT_PLAN.md §2. Add docker-compose with services: api (FastAPI/uvicorn), db (Postgres 16), frontend (Vite dev or built static), and caddy as reverse proxy. Add a `/api/health` endpoint and a React page that fetches and displays it. Include pyproject.toml with pytest, SQLAlchemy, Alembic, Authlib, yfinance, apscheduler. Provide a .env.example. Add one passing pytest test. Don't implement business logic yet."

### Phase 1 — Database, models & migrations
**Goal:** Implement the data model from §4.
**Deliverables:** SQLAlchemy models (users, stocks, option_positions, ledger_entries, market_snapshots), Pydantic schemas, Alembic initial migration, DB session dependency.
**Verify:** `alembic upgrade head` creates all tables; a seed script inserts a demo user + stock + position; model unit tests pass.

> **Claude Code prompt:**
> "Implement the SQLAlchemy 2.0 models and Pydantic schemas for the tables defined in PROJECT_PLAN.md §4, with the listed enums and foreign keys. Set up Alembic and generate the initial migration. Add a DB session dependency for FastAPI and a seed script. Write pytest tests that create and query each model. Use Postgres via the docker-compose db service."

### Phase 2 — Google auth & multi-user isolation
**Goal:** Login working; all data scoped per user.
**Deliverables:** Google OAuth flow (Authlib), JWT/session cookie, `get_current_user` dependency, login/logout endpoints, protected routes, React login screen + auth context.
**Verify:** Two different Google accounts log in and each sees only their own seeded data; unauthenticated API calls return 401; a test asserts cross-user access is blocked.

> **Claude Code prompt:**
> "Add Google OAuth 2.0 login using Authlib to the FastAPI backend, issuing a signed JWT in an httpOnly cookie. Create a `get_current_user` dependency and apply it to all data routes so every query is filtered by user_id. Build the React login page, an auth context/provider, and route guards. Add a test proving user A cannot read user B's positions. Read client ID/secret from env."

### Phase 3 — Market data service (yfinance)
**Goal:** The provider abstraction + yfinance implementation + caching.
**Deliverables:** `MarketDataProvider` interface (§3), `YFinanceProvider` (quote, history, expirations, option chain), DB snapshot caching with TTL, API endpoints to fetch quote/history/chain for a symbol.
**Verify:** Endpoints return real data for AAPL/MSFT; second call within TTL is served from cache (assert no network hit); handles bad symbols gracefully.

> **Claude Code prompt:**
> "Implement the MarketDataProvider Protocol from PROJECT_PLAN.md §3 and a YFinanceProvider using the yfinance library: get_quote, get_price_history(period, interval), get_option_expirations, get_option_chain. Cache results in the market_snapshots table with a configurable TTL and serve from cache when fresh. Expose FastAPI endpoints for each. Add tests with yfinance mocked, plus error handling for invalid symbols and rate limits."

### Phase 4 — Positions CRUD & lifecycle engine
**Goal:** Log and manage CC/CSP operations; ledger stays correct.
**Deliverables:** CRUD endpoints for stocks and option_positions; lifecycle actions (open, roll, buy-to-close, expire, assign) that write `ledger_entries`; `services/pnl.py`.
**Verify:** Unit tests for each lifecycle path assert correct ledger entries and realized P&L (e.g., CSP expired worthless → premium booked; CSP assigned → cash→shares + effective basis; CC assigned → shares called away + capital gain).

> **Claude Code prompt:**
> "Implement CRUD for stocks and option_positions, plus lifecycle actions (roll, buy_to_close, mark_expired, mark_assigned) in services/pnl.py. Each action must create the correct immutable ledger_entries and update position status per PROJECT_PLAN.md §4–5.5. Rolls link via rolled_to_id. Write thorough pytest cases for every covered-call and CSP outcome, asserting resulting ledger entries and realized P&L totals."

### Phase 5 — Metrics & analytics engine
**Goal:** All derived numbers from §4.
**Deliverables:** `services/metrics.py` — DTE, net premium, return on capital, annualized yield, distance to strike, assignment-risk proxy (delta/moneyness), unrealized P&L from current marks; dashboard aggregation endpoints (KPIs, monthly income, P&L curve, win rate).
**Verify:** Golden-value tests (hand-computed examples) confirm yield/annualization math; aggregation endpoint matches a fixture portfolio.

> **Claude Code prompt:**
> "Implement services/metrics.py with all derived metrics in PROJECT_PLAN.md §4, and dashboard aggregation endpoints returning KPIs, monthly premium income, cumulative realized P&L series, unrealized P&L (using current option marks from the market service), and win rate. Add pytest golden-value tests with hand-calculated expected results for annualized yield and return-on-capital."

### Phase 6 — Frontend: dashboard & core views
**Goal:** The UI from §5.1–5.3.
**Deliverables:** Dashboard with KPI cards + income bar chart + P&L line (Recharts), open-positions table (sortable, color-coded by assignment risk), Covered Calls and CSP views, TanStack Query data layer.
**Verify:** Playwright e2e: log in, see seeded positions, sort by DTE, KPI numbers match the API; visual check of charts.

> **Claude Code prompt:**
> "Build the React dashboard per PROJECT_PLAN.md §5.1–5.3 using TanStack Query, Tailwind, shadcn/ui, and Recharts: KPI cards, monthly-income bar chart, cumulative P&L line, and a sortable open-positions table color-coded by assignment risk, plus dedicated Covered Calls and CSP views. Wire to the existing API. Add a Playwright test that logs in and verifies KPIs and sorting."

### Phase 7 — Stock detail, charts & trade modeling
**Goal:** The §5.4 stock page.
**Deliverables:** Candlestick history (lightweight-charts) with strike-line overlays, live quote panel, options-chain explorer that models a prospective CC/CSP (premium, yield, breakeven) before logging it, per-name P&L.
**Verify:** Strikes render at correct prices; selecting a chain strike shows correct modeled metrics matching `services/metrics.py`.

> **Claude Code prompt:**
> "Build the stock detail page per PROJECT_PLAN.md §5.4: candlestick chart (lightweight-charts) with horizontal strike lines for that stock's open positions, a live quote panel, and an options-chain explorer where selecting an expiration+strike shows modeled premium, annualized yield, and breakeven for a hypothetical CC or CSP. Add a 'Log this position' action that prefills the create form. Reuse metrics endpoints; add component tests."

### Phase 8 — Ledger, reports & exports
**Goal:** §5.6.
**Deliverables:** Ledger page (filterable, realized vs unrealized), CSV/Excel export, yearly tax grouping.
**Verify:** Exported file totals reconcile with dashboard P&L; filters return correct subsets.

> **Claude Code prompt:**
> "Build the ledger/reports page per PROJECT_PLAN.md §5.6: filterable table of ledger_entries (by stock/strategy/date), realized vs unrealized split, yearly grouping, and CSV + Excel export endpoints. Add a test that the export totals reconcile exactly with the dashboard's realized P&L."

### Phase 9 — Scheduled jobs & automation
**Goal:** Keep data fresh and process expirations.
**Deliverables:** APScheduler jobs — periodic quote/option refresh for held symbols, daily expiration sweep that flags past-expiry positions for outcome confirmation, optional email/notification summary.
**Verify:** A position expiring "yesterday" is flagged on job run; refresh updates snapshots; job failures are logged and retried.

> **Claude Code prompt:**
> "Add APScheduler jobs in backend/app/jobs: (1) refresh quotes and option marks for all symbols with open positions on a configurable interval, writing to market_snapshots; (2) a daily expiration sweep that sets past-expiry OPEN positions to a 'needs review' state and notifies the owning user. Make schedules env-configurable, log failures, and add tests using a mocked clock."

### Phase 10 — Hardening, deploy & docs
**Goal:** Production-ready self-host.
**Deliverables:** Caddy TLS config, production docker-compose, backups (pg_dump cron), rate-limit/error handling, README with setup, `.env` validation, security pass (CSRF on cookies, secrets handling), seed/demo toggle.
**Verify:** Fresh `docker compose -f docker-compose.prod.yml up` on the Ubuntu box serves HTTPS, Google login works end-to-end, backup script produces a restorable dump.

> **Claude Code prompt:**
> "Prepare OptStr for production self-hosting: a docker-compose.prod.yml, Caddyfile with automatic HTTPS, a pg_dump backup script + cron, environment validation on startup, CSRF protection for cookie auth, structured logging, and a README covering Ubuntu setup and Google OAuth credential configuration. Run a security review of auth and data-scoping. Confirm a clean deploy serves HTTPS and login works."

### Phase 11 — Outcome confirmation, upcoming expirations & settings
**Goal:** Close the loop on Phase 9 automation — give users a UI workflow to resolve `NEEDS_REVIEW` positions, surface upcoming expirations on the dashboard (§5.1), and add a Settings page (§5.7).
**Deliverables:**
- Backend: `user_settings` table (`default_fee_per_contract`, `display_currency`); `GET /api/settings` + `PUT /api/settings` endpoints; new `GET /api/dashboard/upcoming-expirations` endpoint returning positions expiring within a configurable look-ahead window (default 30 days) with per-position action hints.
- Frontend: "Upcoming Expirations" card on the Dashboard (split into ≤7 days and 8–30 day buckets, with ITM warning badges); `NEEDS_REVIEW` positions highlighted in the positions list with quick-action buttons (Expire / Assign / Close) that call the existing lifecycle endpoints; Settings page (`/settings`) with default-fee and currency fields; Notifications deep-link to the relevant position page.
- Alembic migration for `user_settings`.
**Verify:** `NEEDS_REVIEW` position can be resolved to `CLOSED_EXPIRED` / `ASSIGNED` / `CLOSED_BOUGHT_BACK` through the UI; upcoming-expirations endpoint returns correct buckets; settings round-trip (save → reload → values persist); suite still green.

> **Claude Code prompt:**
> "Implement Phase 11 of OptStr per PROJECT_PLAN.md §6 Phase 11. Add a `user_settings` table with `default_fee_per_contract` (Decimal) and `display_currency` (str, default 'USD'), plus GET/PUT /api/settings endpoints scoped by user. Add GET /api/dashboard/upcoming-expirations returning OPEN and NEEDS_REVIEW positions grouped into ≤7 days and 8–30 day buckets with assignment-risk hints. In the frontend, add an Upcoming Expirations card to the Dashboard, highlight NEEDS_REVIEW positions in the positions list with a warning badge and quick-action buttons that call the existing lifecycle endpoints, and add a Settings page. Deep-link notification items to the relevant position. Alembic migration for user_settings. Tests for new endpoints."

---

## 7. Working Effectively with Claude Code

- **Keep `PROJECT_PLAN.md` and a `CLAUDE.md` in the repo.** Run `/init` early so Claude Code learns conventions; reference plan sections by number in prompts.
- **One phase per session.** Start each with "Read PROJECT_PLAN.md §X and implement it." End each by asking Claude Code to run the phase's verification and show results.
- **Tests are the contract.** Insist every phase ships passing tests; they're how you trust the P&L math.
- **Commit per phase** on a feature branch; use `/security-review` before merging auth and deploy phases.
- **Lock the data model early.** Schema changes ripple; finalize §4 before Phase 4+ and use Alembic migrations for any change.
- **Mock yfinance in tests** so the suite is fast and offline; only hit the live API in a couple of integration tests.

---

## 8. Key Risks & Decisions

| Risk / Decision | Mitigation |
|---|---|
| yfinance is unofficial, rate-limited, occasionally breaks | Provider abstraction + DB caching + graceful degradation; plan a paid provider (Tradier/Polygon) as a later drop-in. |
| Options Greeks/IV from yfinance can be missing or stale | Treat delta as a risk *proxy*, label data as delayed, compute moneyness as a fallback. |
| P&L correctness (assignment, rolls, fees) | Immutable ledger + exhaustive golden-value tests; never mutate history, only append. |
| Multi-user data leakage | Enforce `user_id` scoping in a single dependency; add an automated cross-user test. |
| Self-host security (exposed to internet) | Caddy TLS, httpOnly+CSRF cookies, no secrets in repo, optional bind to LAN/VPN only. |
| Scope creep | v1 is tracking only — no trade execution, no streaming; revisit after it's stable. |

---

## 9. Suggested Timeline (solo, with Claude Code)

| Phase | Focus | Rough effort |
|---|---|---|
| 0–1 | Scaffold + data model | 1–2 sessions |
| 2 | Google auth + multi-user | 1 session |
| 3 | yfinance market service | 1 session |
| 4–5 | Lifecycle + metrics (the core) | 2–3 sessions |
| 6–7 | Dashboard + stock detail UI | 2–3 sessions |
| 8–9 | Ledger/exports + scheduled jobs | 1–2 sessions |
| 10 | Hardening + deploy | 1 session |

A working internal MVP (login → log positions → see dashboard) is reachable by the end of Phase 6.

---

## 10. Future Enhancements (post-v1)
- Additional data providers (Tradier, Polygon, IBKR) and real Greeks/IV.
- Broker import (CSV from Fidelity/Schwab/IBKR) to auto-populate positions.
- Wheel-strategy tracking (CSP → assignment → CC → called away → repeat) as a linked chain view.
- Probability-of-profit modeling and "what-if" roll simulators.
- Alerts (email/Telegram) on assignment risk or expiration.
- Mobile-optimized PWA.
