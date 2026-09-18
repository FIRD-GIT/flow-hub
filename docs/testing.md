# FLOW Hub — Testing & Verification

**Date:** 2026-09-11 · **Baseline:** backend 130/130 passing; frontend build green.

## 1. Backend test suite

```bash
cd backend
DATABASE_URL=sqlite:///./test.db python3 -m pytest -q
```

- Root `conftest.py` overrides `get_db` with an in-memory-file SQLite engine,
  creates/drops all tables per test.
- As of the project-completion phase: **130 passed, 1 warning** (~6 s).
  The warning is a third-party FastAPI/starlette httpx deprecation notice.

Coverage areas (by file):

| File | Covers |
|---|---|
| `test_conftest` (root) | app health, API root, job CRUD baseline |
| `test_trading.py` | signal lifecycle, performance summary, outcome updates, backtest validation (incl. 15m/1h acceptance and unsupported-timeframe rejection), no signal mutation on backtest |
| `test_risk_engine.py` | pre-trade risk guard decisions |
| `test_signal_outcome_tracker.py` | TP/SL resolution, expiry, conservative same-candle loss |
| `test_backtest_engine.py` + variants | chronological engine, costs, assumptions, no-edge behaviour, walk-forward windows, sensitivity, end-of-data |
| `test_edge_families.py` / `test_bot2_and_regime.py` / `test_liquidity_sweep.py` | strategy research families (regression-guarded; behaviour frozen) |
| `test_jobs.py`, `test_agents.py`, `test_health.py`, `test_flow.py`, `test_discovery.py`, `test_email_updates.py` | routers |
| `test_yahoo_normalization.py` | market-data normalization |

## 2. Frontend verification

```bash
cd frontend
npm run build        # next build — compiles, type-checks, lints
```

`next build` performs the TypeScript type check and Next.js lint, so it is the
primary frontend gate. There is no separate jest suite yet (see §4).

## 3. API smoke test (startup / restart integrity)

```bash
cd backend
rm -f /tmp/flowhub_smoke.db
DATABASE_URL=sqlite:////tmp/flowhub_smoke.db python3 scripts/smoke_test.py
```

Validates: fresh DB init, `/api` and `/api/health/`, job create/list, signal
create/list, **duplicate-signal 409 guard**, performance summary, and **restart
preservation** (new lifespan over the same DB retains rows).

## 4. Known gaps (deferred)

| Gap | Priority | Note |
|---|---|---|
| Frontend jest suite | Medium | `package.json` declares `jest` but no jest config/tests exist; `@babel/preset-typescript` is not installed, so `npm test` is not wired up. Verified via `npm run build` for now. |
| Migration path coverage | Medium | `create_all` is the app source of truth; Alembic exists but schema-upgrade tests are not automated. |
| Dependency vulnerability scan | Medium | `pip-audit` / `npm audit` are not installed in this environment; run before deploys. |

## 5. CI

`.github/workflows/ci.yml` (push/PR on main/master): Python 3.11 setup →
`compileall` → `pytest -q` → backend Docker build. Frontend build/jest are not in
CI yet — recommended next step.