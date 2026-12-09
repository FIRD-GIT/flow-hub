# FLOW Hub — Development Guide

**Date:** 2026-09-11

## 1. Prerequisites

- Python 3.11+ (tested on 3.14 locally; CI uses 3.11)
- Node.js 18+/20 (Docker uses Node 20)
- Docker & Docker Compose (optional, for the full stack)
- PostgreSQL 15 (optional; SQLite works for local dev)

## 2. Backend setup

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example ../.env        # or backend/.env
```

Run with SQLite for local development (no Postgres needed):

```bash
cd backend
DATABASE_URL=sqlite:///./flowhub.db uvicorn app.main:app --reload --port 8000
```

or with Postgres:

```bash
createdb flowhub   # once
cd backend
alembic upgrade head               # if using migrations
uvicorn app.main:app --reload --port 8000
```

The lifespan creates tables idempotently on startup (`Base.metadata.create_all`),
so a fresh DB is initialised automatically.
For an existing/deployed database, apply migrations with `alembic upgrade head`
before starting the updated backend.

## 3. Frontend setup

```bash
cd frontend
npm install
npm run dev                        # http://localhost:3000
```

Set `NEXT_PUBLIC_API_URL` if the backend is not on `http://localhost:8000`.

## 4. Configuration

All backend settings are documented in `docs/configuration.md` and seeded in
`.env.example`. Key ones for day-to-day dev:

```bash
DATABASE_URL=sqlite:///./flowhub.db   # or Postgres DSN
DEBUG=true                            # dev only
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

## 5. Running the full stack with Docker

```bash
cp .env.example .env
docker-compose up --build
```

- Frontend: http://localhost:3000
- API + OpenAPI docs: http://localhost:8000/docs
- Healthz: http://localhost:8000/healthz

The macro updater runs inside the backend APScheduler process. A cloud deployment
must keep one scheduler-owning backend replica unless a distributed scheduler
lock is added; multiple replicas would run duplicate scans. Persist PostgreSQL
and clip storage outside the container, and keep the OpenRouter model set to an
explicit `:free` id to prevent paid model use.

## 6. Common tasks

| Task | Command |
|---|---|
| Backend tests | `cd backend && pytest -q` |
| Backend compile check | `cd backend && python -m compileall -q app tests` |
| Frontend production build | `cd frontend && npm run build` |
| Frontend dev | `cd frontend && npm run dev` |
| API smoke test | `cd backend && DATABASE_URL=sqlite:////tmp/smoke.db python scripts/smoke_test.py` |
| Backtest helper | `cd backend && python scripts/run_backtest.py --symbol BTCUSD --lookback-days 7` |

## 7. Code conventions

- **Timestamps are UTC** — always use `app.utils.clock.naive_utcnow()` (or
  `utcnow()` for tz-aware) for persisted datetimes.
- **No raw SQL** — use SQLAlchemy ORM; validators live in Pydantic schemas.
- **No execution code** — the trading domain is alerts-only; do not add order
  placement, exchange credentials, or autonomous execution.
- **Reports are append-only** — research evidence in `reports/` and
  `research/backtests/` is immutable; never delete or rewrite failed experiments.
- **Frontend** — TypeScript strict types in `src/types/`; keep components small;
  surface loading/empty/error states on every page.
- **Logging** — use module loggers (`logging.getLogger("flow.*")`); never log
  credentials or personal data.

## 8. Verification before pushing

1. `python -m compileall -q app tests` (backend)
2. `pytest -q` (backend, must be green)
3. `npm run build` (frontend, must pass type + lint checks)
4. Review `git diff` — no research reports modified, no trading-behaviour changes.