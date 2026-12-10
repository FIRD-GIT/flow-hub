# FLOW Hub — Configuration Reference

**Scope:** application configuration only. Trading-related settings documented
here are paper-only; the optional native scanner is disabled by default and
never invokes broker execution.

## 1. Environment variables

All settings live in `backend/app/config.py` (pydantic-settings) and are read from
environment / `.env` (path `backend/.env` per `SettingsConfigDict(env_file=".env")`).
Copy `.env.example` → `backend/.env` to start.

### Core (all implemented in config.py)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql://flowhub:flowhub_password@localhost:5432/flowhub` | SQLAlchemy DSN. Use `sqlite:///./flowhub.db` for local/test runs. |
| `REDIS_URL` | `redis://localhost:6379` | Redis DSN (defined; only used if a feature needs cache/broker). |
| `SECRET_KEY` | `dev-secret-key` | Development-only signing material. **Change in production**; never commit a real value. |
| `DEBUG` | `false` | FastAPI debug mode. **Do not enable in production.** |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | **Comma-separated string** (not JSON). Credentials mode is auto-disabled if `*` is used. |

### Third-party / integrations

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | `""` | Optional LLM for FLOW chat reasoning. Empty → `ai_status: not_configured` (grey). |
| `FLOW_MODEL` | `meta-llama/llama-3.2-3b-instruct:free` | OpenRouter model id for the FLOW chat path. |
| `MACRO_API_BASE_URL` | `https://openrouter.ai/api/v1` | Macro-only OpenAI-compatible endpoint. Only OpenRouter and Google AI Studio HTTPS origins are allowed. |
| `MACRO_API_KEY` | `""` | Macro provider key. OpenRouter falls back to `OPENROUTER_API_KEY`; Google AI Studio requires this setting. |
| `MACRO_MODEL` | `meta-llama/llama-3.2-3b-instruct:free` | Macro reasoning model. OpenRouter IDs must end in `:free`; Google AI Studio permits the allowlisted free-tier Gemini models. |
| `MACRO_FALLBACK_MODEL` | `gemini-3.8-flash` | Optional free model tried after the primary returns HTTP 404, 429, or 503. On OpenRouter, `FLOW_MODEL` is used unless this value ends in `:free`. |
| `MACRO_SCAN_INTERVAL_HOURS` | `4` | Interval for evidence ingestion and optional macro brief generation. HTTP 429 is recorded and does not abort the scheduler. |
| `PAPER_EXECUTE` | `false` | Off by default. The separate OANDA practice runner refuses order placement unless explicitly enabled; it is not launched by the cloud scheduler. |
| `ADZUNA_APP_ID` / `ADZUNA_API_KEY` / `REED_API_KEY` | `""` | Job-board API credentials for the Discovery Inbox. |
| `TWELVE_DATA_API_KEY` | `""` | Optional market-data key (backend only, no trading). |

### Macro evidence sources

The scheduled macro scan uses no-key public sources: official U.S. Treasury
2-year/10-year yields and Federal Reserve monetary-policy RSS; CFTC Disaggregated
futures data for COMEX Gold managed-money positions; CFTC TFF data for the USD
Index; Yahoo Finance daily DXY and GC=F closes; and bounded Google News RSS
headlines as secondary context. Economic-calendar events come from the existing
secondary calendar feed. Source failures are recorded independently so one
unavailable feed does not prevent the others from being stored.

Gold CFTC evidence is kept separate from USD Index positioning and must be no
older than 14 days to count as fresh. Macro synthesis only includes the latest
eligible Gold and USD Index rows, up to six recent headlines per RSS feed, and
bounded snippets; stale COT/headline items are excluded. Headline text is
untrusted secondary evidence, not a verified geopolitical data source. Missing
or stale core inputs keep a generated brief marked `insufficient_evidence` and
non-actionable; a generated macro brief is research context, not a trading
signal.

### Risk guardrails (read-only; alerts only — no auto-execution)

| Variable | Default |
|---|---|
| `MAX_DAILY_LOSS_PERCENT` / `MAX_CONCURRENT_OPEN_RISK_PERCENT` / `MAX_OPEN_POSITIONS_PER_SYMBOL` / `RISK_PER_TRADE_PERCENT` / `MAX_TOTAL_RISK_PERCENT` | 2.0 / 2.0 / 1 / 0.5 / 2.0 |

### Paper-only native breakout scanner

| Variable | Default | Purpose |
|---|---|---|
| `ENABLE_NATIVE_BREAKOUT_SCANNER` | `false` | Enables the scheduled XAUUSD 15-minute breakout scanner. Signals pass through the existing fresh macro-bias filter and paper-trade ledger; they never place broker orders. |

When enabled, the scanner evaluates the latest closed candle only. Paper position
sizing uses the active `PAPER_RISK_PCT` setting (default `0.015`), and the
candle-timestamp event key prevents duplicate paper trades and Telegram cards.

### Job Discovery Inbox & Email Updates

| Variable | Default | Purpose |
|---|---|---|
| `GREENHOUSE_BOARDS` | `""` | Comma-separated Greenhouse tokens (explicitly permitted boards). |
| `DISCOVERY_SOURCES_FILE` | `""` | Optional JSON allowlist overriding `GREENHOUSE_BOARDS` (schema: `backend/config/discovery_sources.json`). |
| `DISCOVERY_REQUEST_TIMEOUT` / `DISCOVERY_REQUEST_DELAY` / `DISCOVERY_MAX_PAGES` | 15.0 / 1.0 / 3 | Politeness/rate limits for job-board polling. |
| `GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET` / `GMAIL_REFRESH_TOKEN` | `""` | Gmail OAuth for the Email Updates Inbox; feature disabled unless all three are set. |
| `GMAIL_LABEL` | `""` | Optional label-scoped read (e.g. `JobApplications`). |
| `APP_CONFIG_DIR` | `config` | Directory for discovery/email allowlist + source config files. |

> The FastAPI trading scan is alerts-only and does not place orders. A separate
> legacy OANDA practice runner is not scheduled or started by the cloud deployment;
> it requires `PAPER_EXECUTE=true` before placing or closing practice orders. Its
> OANDA endpoint is hardcoded to `practice`, not a live account. Do not configure
> broker credentials in production unless intentionally running that isolated
> practice workflow.

## 2. Timezone policy (authoritative)

- All persisted datetimes are **UTC**.
- Storage layer uses `DateTime(timezone=True)` where supported.
- Application code uses `backend/app/utils/clock.py::naive_utcnow()` — a deliberate
  **naive-UTC** convention that avoids SQLite/PostgreSQL timezone mismatches.
- Serialization to the frontend is ISO-8601 UTC with a trailing `Z` where the field
  is documented as UTC (see `docs/architecture.md`).

**Do not mix local-time datetimes into persisted records.** Any new datetime field
must go through `naive_utcnow()` or an explicit `datetime.now(timezone.utc)`.

## 3. Missing values / validation

- `config.py` uses `pydantic-settings` with documented defaults — a missing optional
  variable falls back to the default rather than raising.
- A malformed `DATABASE_URL` raises at engine-creation time with SQLAlchemy's clear
  traceback (checked in Cycle 7 verification).
- Secrets are never printed to logs anywhere in the codebase
  (grep-verified in `docs/security-review.md`).

## 4. Secrets handling

- `.env` is listed in `.gitignore`; **never commit it**.
- `.env.example` contains placeholder values only — no real credentials.
- The credentials this app consumes are third-party API keys (job boards,
  OpenRouter/Gemini, Gmail); none of them are trading or broker credentials.

## 5. Data & report directories

- `reports/` at the repository root holds all generated research/quality reports —
  treat as append-only evidence; do not delete failed experiments.
- `backend/data/` holds extended datasets and caches.
- Neither path is currently configurable via environment variable; changing them
  requires a code change. (Recorded as a deferred enhancement — see the completion
  report's Remaining Work section.)

## 6. Production checklist

1. `DEBUG=false`; serve the frontend with nginx or `next start`, not the API process.
2. Set `CORS_ORIGINS` explicitly — never `*` remotely.
3. Postgres DSN with a real password; never commit it. Replace `SECRET_KEY` with a
   long random value.
4. Follow the CSP/origin guidance in `docs/architecture.md` §"Production hardening"
   and `docs/security-review.md` §3.
5. All timestamps are UTC regardless of host timezone (§2 policy).
