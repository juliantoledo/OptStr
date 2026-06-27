# OptStr — Options Strategy Tracker

A self-hosted, multi-user web dashboard for tracking **covered calls (CC)** and **cash-secured puts (CSP)**. OptStr tracks the stocks you own, the cash you've reserved for puts, every option position through its full lifecycle, and a complete P&L ledger — so you always know your realized and unrealized profit/loss.

> ⚠️ **Disclaimer:** OptStr is a tracking and information tool, **not investment advice**. It never executes trades or moves money. Market data (via yfinance) is delayed and provided as-is.

---

## Features

- 📈 **Stock tracker** — owned shares, average cost basis, and cash reserved for puts, per user.
- 🟢 **Covered Calls & Cash-Secured Puts views** — strike vs. price, premium, DTE, annualized yield, breakeven, assignment risk.
- 🧮 **Immutable P&L ledger** — auditable realized/unrealized P&L across every operation (open, roll, buy-to-close, expire, assign).
- 📊 **Dashboard & charts** — premium income over time, cumulative P&L curve, KPI cards, and price charts with strike lines overlaid.
- 🔍 **Options-chain explorer** — model a prospective CC/CSP (premium, yield, breakeven) before logging it.
- 🔐 **Multi-user** — Google login; each user's portfolio is fully isolated.
- ⏱️ **Scheduled refresh** — periodic quote/option updates and a daily expiration sweep.

See [`PROJECT_PLAN.md`](./PROJECT_PLAN.md) for the full specification and [`CLAUDE.md`](./CLAUDE.md) for development conventions.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI (Python 3.11+), SQLAlchemy 2.0, Alembic, Pydantic v2 |
| Database | PostgreSQL |
| Auth | Google OAuth 2.0 (Authlib), JWT in httpOnly cookie |
| Market data | yfinance (behind a swappable provider interface) |
| Jobs | APScheduler |
| Frontend | React + Vite + TypeScript, Tailwind CSS, shadcn/ui, TanStack Query |
| Charts | Recharts, lightweight-charts |
| Infra | Docker + docker-compose, Caddy (reverse proxy / TLS) |
| Tests | pytest (backend), Vitest + Playwright (frontend/e2e) |

---

## Project Status

🚧 **Early development.** Built in phases — see [`PROJECT_PLAN.md` §6](./PROJECT_PLAN.md).

- [ ] Phase 0 — Foundation & scaffolding
- [ ] Phase 1 — Database, models & migrations
- [ ] Phase 2 — Google auth & multi-user isolation
- [ ] Phase 3 — Market data service (yfinance)
- [ ] Phase 4 — Positions CRUD & lifecycle engine
- [ ] Phase 5 — Metrics & analytics engine
- [ ] Phase 6 — Frontend dashboard & core views
- [ ] Phase 7 — Stock detail, charts & trade modeling
- [ ] Phase 8 — Ledger, reports & exports
- [ ] Phase 9 — Scheduled jobs & automation
- [ ] Phase 10 — Hardening, deploy & docs

---

## Getting Started (local development)

### Prerequisites
- [Docker](https://docs.docker.com/get-docker/) and Docker Compose
- A Google Cloud OAuth 2.0 Client ID/Secret (needed from Phase 2 onward)

### Run it
```bash
# 1. Clone
git clone https://github.com/<your-username>/optstr.git
cd optstr

# 2. Configure environment
cp .env.example .env
# edit .env and fill in the values (see below)

# 3. Start the stack
docker compose up --build
```

By default the app is served via Caddy; the API lives under `/api` (e.g. health check at `/api/health`).

### Environment variables (`.env`)
| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | Secret for signing JWT session cookies |
| `GOOGLE_CLIENT_ID` | Google OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret |
| `FRONTEND_URL` | Base URL of the frontend (for OAuth redirects) |
| `MARKET_DATA_TTL_SECONDS` | Cache TTL for yfinance snapshots |

> Never commit your real `.env` — only `.env.example` is tracked.

---

## Development

```bash
# Backend tests
cd backend && pytest

# Database migrations
cd backend && alembic upgrade head
cd backend && alembic revision --autogenerate -m "describe change"

# Frontend dev server
cd frontend && npm run dev

# Frontend / e2e tests
cd frontend && npm run test
cd frontend && npx playwright test
```

Built with **Claude Code**, one phase at a time. Start a session in the repo, run `/init`, then follow [`PHASE_0_KICKOFF.md`](./PHASE_0_KICKOFF.md).

---

## Project Structure
```
optstr/
├── backend/          # FastAPI app, models, services, jobs, tests
├── frontend/         # React + Vite + TypeScript dashboard
├── docker-compose.yml
├── Caddyfile
├── PROJECT_PLAN.md   # Full spec & phased roadmap
├── CLAUDE.md         # Development conventions
└── PHASE_0_KICKOFF.md
```

---

## Contributing
This is a personal project, but the build is structured so each phase ships with passing tests. If you fork it: keep the ledger immutable, scope every query by `user_id`, and add golden-value tests for any P&L math.

## License
MIT — see [`LICENSE`](./LICENSE).
