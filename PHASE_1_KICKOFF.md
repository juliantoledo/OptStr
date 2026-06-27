# Phase 1 — Database, Models & Migrations (Kickoff)

Start this **after Phase 0 is verified** (stack runs, `/api/health` healthy, pytest passing). Work on a `phase-1` branch.

## Goal
Implement the full data model from `PROJECT_PLAN.md` §4: SQLAlchemy 2.0 models, Pydantic schemas, the Alembic initial migration, a DB session dependency, and a seed script — all covered by tests. **No auth, market data, or business logic yet.**

## Before you start
```bash
git checkout -b phase-1
```

## Paste this prompt into Claude Code

```
Read PROJECT_PLAN.md §4 (data model) and §6 Phase 1, plus CLAUDE.md, then implement Phase 1.

Implement these SQLAlchemy 2.0 models in backend/app/models/ (use Mapped/mapped_column, Decimal for money, never float; date for expirations/open/close; timestamptz for audit timestamps):

- users:           id, google_sub (unique), email, name, avatar_url, created_at, last_login
- stocks:          id, user_id→users, symbol, shares_owned, avg_cost_basis, cash_reserved_for_puts, notes, created_at
- option_positions: id, user_id→users, stock_id→stocks (nullable), strategy enum(COVERED_CALL|CASH_SECURED_PUT),
                    status enum(OPEN|CLOSED_EXPIRED|CLOSED_BOUGHT_BACK|ASSIGNED|ROLLED), symbol, contracts,
                    strike, expiration, open_date, premium_received, fees, close_date (nullable),
                    close_cost (nullable), assigned (bool), rolled_to_id→option_positions (nullable), notes
- ledger_entries:  id, user_id→users, position_id→option_positions (nullable),
                    entry_type enum(PREMIUM_IN|BUYBACK_OUT|FEE|ASSIGNMENT|DIVIDEND|STOCK_PNL|ADJUSTMENT),
                    amount, currency, occurred_on, created_at, memo
- market_snapshots: id, symbol, kind enum(QUOTE|OPTION|HISTORY), payload (jsonb), fetched_at

Then:
- Pydantic v2 schemas in backend/app/schemas/ (Create / Read variants where useful).
- Configure Alembic against the Postgres db service and generate the initial migration; `alembic upgrade head` must create all tables.
- A DB session dependency for FastAPI in app/db.py.
- A seed script (scripts/seed.py) inserting one demo user with a couple of stocks, a sample covered call, and a sample cash-secured put.
- pytest tests in backend/tests/ that create and query each model, exercise the enums and the rolled_to_id self-reference, and confirm foreign-key relationships load.

Enforce the golden rules from CLAUDE.md: money as Decimal, enums matching §4 exactly, and do NOT add derived columns (DTE, yield, etc. are computed later in services/metrics.py — not stored).

When done, run the Phase 1 verification:
- alembic upgrade head (show it creating tables)
- python scripts/seed.py (show it inserting the demo data)
- pytest (show it passing)
Report results and the final list of tables.
```

## Verification checklist (Phase 1 is done when)
- [ ] `alembic upgrade head` creates all five tables with correct columns/enums.
- [ ] `scripts/seed.py` inserts a demo user, stocks, one CC, and one CSP.
- [ ] Model tests pass, including the `rolled_to_id` self-reference and FK relationships.
- [ ] No derived/computed columns were stored.
- [ ] Migration committed on `phase-1`; merge to `main` when green.

## Next
**Phase 2 — Google auth & multi-user isolation** (`PROJECT_PLAN.md` §6). Run `/security-review` before merging that one.
```
"Read PROJECT_PLAN.md §6 Phase 2 and CLAUDE.md, then implement Google OAuth login and per-user data scoping with a cross-user isolation test."
```
