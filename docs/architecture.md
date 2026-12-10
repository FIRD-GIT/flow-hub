# FLOW Hub — Architecture

**Date:** 2026-09-11 · **Status:** application review complete; trading research frozen.

## 1. Overview

FLOW Hub is a local-first, single-user research and operations platform. It is a
**manual signal / research platform only** — there is no broker connection, no
order-execution path, and no autonomous trading. The trading subsystem is
alerts-only and paper-only (see `docs/trading-scope.md`).

```
┌──────────────────┐        ┌──────────────────────┐
│  Next.js 14 FE   │  HTTP  │  FastAPI backend      │
│  (localhost:3000)│ ──────▶│  (localhost:8000)     │
│  Tailwind/Lucide │        │  routers → services   │
└──────────────────┘        │  → SQLAlchemy models  │
                            └──────────┬────────────┘
                                       │
                ┌──────────────────────▼───────────────┐
                │  PostgreSQL (prod) / SQLite (local)   │
                │  Redis (cache; optional locally)      │
                └───────────────────────────────────────┘
```

## 2. Backend internals (`backend/app/`)

| Module | Responsibility |
|---|---|
| `main.py` | FastAPI app, lifespan (create_all + scheduler start/stop), CORS, static mount |
| `config.py` | pydantic-settings: all env configuration (see `docs/configuration.md`) |
| `database.py` | SQLAlchemy engine + `get_db` dependency |
| `models/` | SQLAlchemy tables: jobs, job_activities, trades, signals, agents, health_checks, activity_logs, opportunities, email_updates |
| `schemas/` | Pydantic request/response models with field validators (signal direction/level checks, backtest symbol/timeframe limits, job status enum) |
| `routers/` | API endpoints — jobs, trading, health, agents, flow, portfolio, discovery, email_updates |
| `services/` | Domain logic: smc_analysis, trading_bot (data + alert generation), backtest_engine, risk_engine, signal_outcome_tracker, health_monitor, flow_ai |
| `tasks/` | APScheduler jobs: trading scan (15 min), job scrapers (6 h), health checks (1 min) |
| `utils/clock.py` | Single source of truth for UTC timestamps |

### Request lifecycle

1. `main.py` lifespan runs `Base.metadata.create_all` (idempotent) and starts the
   scheduler.
2. Request → router → `get_db` session → service → model.
3. Mutations use explicit `db.commit()` / `db.rollback()`; failures return
   4xx/5xx via `HTTPException` with safe messages.

### Scheduled tasks (alerts-only)

- `trading_tasks.run_trading_analysis()` — every 15 min. Fetches OHLC for
  BTCUSD/ETHUSD/XAUUSD/EURUSD, runs SMC analysis, persists **pending alerts** with
  a 15-min cooldown and duplicate/pending guard. **Never places an order.**
- `health_tasks.run_health_checks()` — every minute, upserts `health_checks`.
- `job_tasks.run_job_scrapers()` — every 6 hours (permitted boards only).

## 3. Frontend internals (`frontend/src/`)

| Module | Responsibility |
|---|---|
| `app/` | Next.js pages: dashboard, jobs (+ detail), trading, health, flow, agents, discovery, email-updates, emails, settings |
| `components/` | Reusable UI (SignalCard, HealthCard, JobCard/List/Form, ChatInterface, Header/Sidebar, ui/*) |
| `hooks/` | `useTrading`, `useJobs`, `useHealth`, `useAgents`, `useDiscovery`, `useEmailUpdates`, `useFLOW` |
| `lib/api.ts`, `types/` | Axios client and shared TypeScript interfaces |

Frontend requests use the same origin in the cloud deployment and route through
Caddy to FastAPI. Local development defaults to `http://localhost:8000`;
`NEXT_PUBLIC_API_URL` can override that when the backend runs elsewhere. The
Trading control panel reads macro, scheduler, and paper-ledger data; protected
manual refresh, scanner, risk, ledger, and Telegram actions require
`PAPER_RISK_CONFIG_TOKEN`, which the browser keeps in page memory only. The
trading page surfaces explicit
`RESEARCH_ONLY` / `NO_VALIDATED_EDGE` / `PAPER_ONLY` / `REJECTED` status banners
and never presents signals as live-ready.

## 4. Data model highlights

- `jobs` + `job_activities`: applications and an immutable activity trail
  (`ondelete=CASCADE` on `job_id`).
- `signals`: alerts-only SMC setups with stable `id`, `outcome` in
  `pending | won | lost | expired | cancelled`, duplicate guard on identical
  pending rows.
- `trades`: paper records only; the risk engine reads from here.
- `opportunities`: discovery inbox with `UNIQUE(source, external_id)` dedupe.
- Timestamps: **UTC across the system** via `utils/clock.py` (naive-UTC convention
  documented in `docs/configuration.md`).

## 5. Build / deployment topology

- `docker-compose.yml`: frontend (Node 20) + backend (Python 3.11) + postgres 15 +
  redis 7 + nginx.
- `nginx/nginx.conf`: TLS/proxy entrypoint for the compose stack.
- `.github/workflows/ci.yml`: compile check + pytest + backend Docker build on
  push/PR to main/master.

## Production hardening (recommended)

1. `DEBUG=false`, explicit `CORS_ORIGINS` (never `*`), replace `SECRET_KEY`.
2. Postgres password from a secret manager; never commit `.env`.
3. Add a proper reverse-proxy CSP:
   ```http
   default-src 'self';
   script-src 'self' 'unsafe-inline';   # Next.js inline bootstrap
   style-src 'self' 'unsafe-inline';
   img-src 'self' data: blob:;
   connect-src 'self';
   ```
4. Run `pip-audit -r backend/requirements.txt` and `npm audit` before deploys.
5. All persisted timestamps must remain UTC (see configuration policy).