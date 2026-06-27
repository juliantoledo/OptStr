# Phase 0 — Foundation & Scaffolding (Kickoff)

This file is your starting point for the first Claude Code session. Follow the steps top to bottom.

## Before you start
1. Create the repo folder and put `PROJECT_PLAN.md`, `CLAUDE.md`, and this file in it.
2. Have a Google Cloud project ready (you'll need OAuth credentials in Phase 2, not now).
3. Open Claude Code in the repo folder and run `/init` so it indexes the repo and reads `CLAUDE.md`.

## Goal of Phase 0
A running skeleton: FastAPI + React (Vite/TS/Tailwind) in a monorepo, wired through docker-compose with Postgres and Caddy, a `/api/health` endpoint, a React page that displays it, and one passing pytest test. **No business logic yet.**

## Paste this prompt into Claude Code

```
Read PROJECT_PLAN.md and CLAUDE.md, then implement Phase 0 (§6, Foundation & scaffolding).

Scaffold a monorepo named optstr using the layout in PROJECT_PLAN.md §2:

Backend (backend/):
- FastAPI app (app/main.py) with a GET /api/health endpoint returning {status:"ok", time:<utc>}.
- pyproject.toml with: fastapi, uvicorn[standard], sqlalchemy>=2, alembic, pydantic>=2, pydantic-settings, authlib, httpx, yfinance, apscheduler, psycopg[binary], python-jose or pyjwt, pytest, pytest-asyncio.
- app/config.py loading settings from environment (pydantic-settings).
- A placeholder app/db.py with the engine/session setup (no models yet).
- tests/test_health.py asserting /api/health returns 200 and status ok.

Frontend (frontend/):
- React + Vite + TypeScript + Tailwind CSS.
- A single page that fetches /api/health and shows the status and timestamp, with a basic Tailwind layout and an "OptStr" header.
- An api client helper in src/lib/ that points at /api.

Infra (repo root):
- docker-compose.yml with services: db (postgres:16, volume, healthcheck), api (build backend, depends_on db, expose 8000), frontend (Vite dev server or built static), caddy (reverse proxy: serve frontend, proxy /api/* to api:8000).
- Caddyfile for local dev (http on a chosen port is fine for now; TLS comes in Phase 10).
- .env.example with: DATABASE_URL, SECRET_KEY, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, FRONTEND_URL, MARKET_DATA_TTL_SECONDS (leave auth values blank).
- .gitignore for Python, Node, and .env.
- A short README with run instructions.

Do NOT implement models, auth, market data, or any business logic — those are later phases.

When done, run the Phase 0 verification:
- docker compose up and confirm the React page renders and shows a healthy status from the API.
- Run pytest and show it passing.
Report the results and any setup notes I need (ports, env values to fill).
```

## Verification checklist (Phase 0 is done when)
- [ ] `docker compose up` starts db, api, frontend, and caddy without errors.
- [ ] Visiting the app shows the OptStr page with a green/healthy status pulled from `/api/health`.
- [ ] `cd backend && pytest` passes.
- [ ] `.env.example` exists; you've copied it to `.env` and filled what's needed.
- [ ] Initial commit made on a `main` branch; create a `phase-1` branch for the next session.

## Next
Move to **Phase 1 — Database, models & migrations** (PROJECT_PLAN.md §6). Start that session with:
"Read PROJECT_PLAN.md §4 and §6 Phase 1, then implement the data model, schemas, Alembic initial migration, and seed script with tests."
