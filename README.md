# FLOW Hub (Full Life Ops Web)

A multi-agent AI workforce platform with job tracking, SMC trading alerts, health monitoring, and a FLOW AI Chief of Staff.

> ## ⚠️ Trading Research Freeze (current status)
>
> ### `Trading strategy discovery is paused.`
> ### `No strategy is approved for live or manual capital use.`
> ### `No prop-firm evaluation is approved.`
> ### `FLOW Hub remains a research and paper-signal platform.`
>
> **Verdicts as of the last research phase:**
> - Bot 1 SMC: **REJECTED** for current US30/XAU research.
> - Bot 2 trend breakout: **REJECTED** for current US30/XAU research.
> - HTF trend, opening-range breakout, volatility momentum, mean-reversion candidates: **REJECTED**.
> - **No candidate passed the final forward-readiness gate.** All have `RESEARCH_ONLY` /
>   `REJECTED` status. Signals shown anywhere in the UI are **PAPER_ONLY alerts**.
>
> **No live trading, no autonomous execution from the FastAPI scheduler, and no
> prop-firm evaluation are part of this deployment.** A separate legacy OANDA
> practice runner is not scheduled and requires `PAPER_EXECUTE=true` before it
> can place or close practice orders. The UI shows `RESEARCH_ONLY`,
> `REJECTED`, `PAPER_ONLY`, and `NO_VALIDATED_EDGE` statuses so nothing is ever
> presented as live-ready. Research will be revisited later; full context is in
> `docs/research-status.md` and `docs/trading-scope.md`.

## Features

- **Job Tracker** - Track graduate job applications from GradCracker, Indeed, Adzuna, Reed, GitHub Jobs
- **Trading Alerts** - SMC (Smart Money Concepts) strategy with alerts-only/paper-trading mode. Uses Kraken public API (BTC/USD, ETH/USD) and Yahoo Finance (XAU/USD, EUR/USD). Alerts-only: NO auto-execution, NO wallet access, NO order placement.
- **Health Checks** - Monitor all services, agents, and external APIs
- **Agent Dashboard** - Multi-agent workforce management (34+ agents)
- **FLOW AI** - Chief of Staff AI assistant via OpenRouter API

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js + TypeScript + Tailwind CSS |
| Backend | Python FastAPI |
| Database | PostgreSQL + SQLAlchemy + Alembic |
| Caching | Redis |
| AI/LLM | OpenRouter API |
| Deployment | Docker Compose |

## Design

- FLOW-like dark theme (background: #0a0e1a, accents: #00d9ff blue, #00ff88 green, #ff3366 red)
- Lucide icons only (no emojis)
- Responsive (mobile, tablet, desktop)

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Node.js 20+
- Python 3.11+

### Development

1. Clone the repository:
   ```bash
   git clone <repo-url>
   cd flow-hub
   ```

2. Create `.env` file:
   ```bash
   cp .env.example .env
   # Edit .env with your API keys
   ```

3. Start all services:
   ```bash
   docker-compose up --build
   ```

4. Access the app:
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Docs: http://localhost:8000/docs

### Environment and secrets

- Copy `.env.example` to `.env` for local development.
- `.env` is local-only and must never be committed; API keys belong only in the
  backend environment.
- `.env.example` contains placeholders and documents the expected variables.

### Tests and CI

Run the backend checks locally:

```bash
cd backend
python -m compileall -q app tests
pytest -q
```

GitHub Actions runs the same Python compile check and pytest suite on pushes and
pull requests targeting `main` or `master`, then builds the backend Docker
image. The workflow is in `.github/workflows/ci.yml`.

Build and run the backend container locally:

```bash
docker build -f backend/Dockerfile backend
docker-compose up -d --build backend
```

The lightweight process health endpoint is:

```bash
curl http://localhost:8000/healthz
```

Expected response:

```json
{"status":"ok","service":"flow-hub-backend","version":"1.0.0"}
```

### Local Development (without Docker)

**Backend:**
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

## Project Structure

```
flow-hub/
├── docker-compose.yml
├── .env.example
├── nginx/
│   └── nginx.conf
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── tailwind.config.js
│   └── src/
│       ├── app/          # Next.js pages
│       ├── components/   # React components
│       ├── hooks/        # Custom hooks
│       ├── lib/          # Utilities
│       └── types/        # TypeScript types
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── alembic/          # Database migrations
│   └── app/
│       ├── main.py       # FastAPI app
│       ├── config.py     # Settings
│       ├── database.py   # SQLAlchemy setup
│       ├── models/       # Database models
│       ├── schemas/      # Pydantic schemas
│       ├── routers/      # API endpoints
│       ├── services/     # Business logic
│       └── tasks/        # Scheduled tasks
└── README.md
```

## Database Schema

- **jobs** - Job applications
- **trades** - Trading history
- **signals** - SMC trading signals
- **agents** - AI agent states
- **health_checks** - Service health status
- **activity_logs** - Agent activity logs

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/jobs | List job applications |
| POST | /api/jobs | Add job application |
| PUT | /api/jobs/:id | Update job application |
| DELETE | /api/jobs/:id | Delete job application |
| GET | /api/trading/signals | Get trading signals |
| POST | /api/trading/signals | Log new signal |
| POST | /api/trading/backtest | Run an in-memory historical SMC simulation |
| GET | /api/trading/analysis/:symbol | On-demand SMC analysis |
| GET | /api/health | Health check all services |
| GET | /api/agents | List all agents |
| POST | /api/flow/query | Query FLOW AI |

- **Trading Data Sources:**
  - Crypto (BTC/USD, ETH/USD): Kraken public REST API (no account/key needed)
  - Forex/Gold (XAU/USD, EUR/USD): Yahoo Finance (free, no key needed)
  - Stocks/Forex (optional): Twelve Data API key (backend-only, optional)
- **Trading Mode:** Alerts-only and paper-trading only. No auto-execution, wallet access, or order placement.
- **Rate Limiting:** 1 request/second max for Kraken, Redis caching (candles: 15min scan interval, ticker: 15s)
- **Multi-timeframe:** 4H (trend), 1H (setup), 15m (entry), 5m/1m (optional)

## Historical SMC Backtests (research-only)

The backtest engine is a historical, alerts-only, paper-trading research tool. It
replays the existing SMC logic in memory using historical 15-minute candles. It
does not place orders, access wallets or exchange accounts, create live signals,
or call FLOW/OpenRouter.

It is **not live trading, an execution simulator with tick-level precision, a
profitability claim, or evidence of future performance**.

### Supported scope

- Symbols: `BTCUSD`, `ETHUSD`, `XAUUSD`, `EURUSD`
- Timeframe: `15m` only in this version
- Data is read through the existing Kraken/Yahoo market-data path, including its
  caching, timeout, retry, and Kraken rate-limit behavior.
- The report states the actual returned data range and any data warnings.

### Request parameters

`POST /api/trading/backtest` accepts:

```json
{
  "symbols": ["BTCUSD"],
  "timeframe": "15m",
  "lookback_days": 7,
  "initial_capital": 10000,
  "risk_per_trade_percent": 0.5,
  "max_total_risk_percent": 2.0,
  "signal_expiry_hours": 24,
  "signal_cooldown_minutes": 15,
  "fee_percent_per_side": 0.10,
  "slippage_percent_per_side": 0.05
}
```

The first version caps `lookback_days` at 30 and rejects unsupported symbols,
timeframes, and invalid risk/cost values.

### Execution assumptions

- One active setup per symbol: a pending entry or an open position blocks another
  setup for that symbol.
- A signal is generated at candle close and cannot fill on that same candle.
- The per-symbol cooldown defaults to 15 minutes.
- All requested symbols share one chronological event stream and one account.
- Risk is allocated only after an entry fills and is released when the position
  resolves.
- Aggregate allocated risk cannot exceed `max_total_risk_percent` of current
  equity.
- Entry and exit slippage are unfavorable and fees use actual entry/exit
  notional on both sides.
- If an OHLC candle touches both TP and SL, the result is conservatively `lost`.
  OHLC data cannot reveal the intrabar order. A pending candle that touches the
  entry and both exits follows the same conservative rule.
- A pending setup whose entry is never reached becomes `not_triggered` after its
  configured lifetime.

### Reading the report

The `signal_flow` / `diagnostics` section describes the research sample:

| Field | Meaning |
|---|---|
| `raw_candidate_signals` | Eligible candle points considered for SMC candidates |
| `accepted_setups` | Candidates accepted into pending state |
| `skipped_pending_setup` | Same-symbol candidate blocked by a pending setup |
| `skipped_open_position` | Same-symbol candidate blocked by an open position |
| `skipped_cooldown` | Candidate inside the per-symbol cooldown |
| `skipped_risk_limit` | Fill blocked by aggregate risk cap |
| `triggered_trades` | Pending setups that reached entry |
| `won_trades` / `lost_trades` | Resolved simulated outcomes |
| `expired_trades` | Positions that reached expiry without TP/SL resolution |
| `not_triggered_setups` | Setups whose entry was never reached |
| `ambiguous_candle_losses` | Conservative same-candle TP/SL losses |
| `gross_pnl_usd` | PnL before fees |
| `net_pnl_usd` | PnL after fees |
| `total_fees_usd` | Entry plus exit fees |
| `win_rate_percent` | Wins divided by wins plus losses; excludes expiry/not-triggered |
| `maximum_drawdown_percent` | Largest equity decline from a prior peak |
| `maximum_concurrent_risk_percent` | Highest allocated open risk observed |
| `turnover_notional_usd` | Sum of simulated entry and exit notionals |

Every report includes this disclaimer:

> Historical simulation only. It uses simplified assumptions and is not investment advice, a profitability claim, or evidence of future performance.

### Reproducible local research workflow

Run the helper below, or send the same request directly to the API:

```bash
python scripts/run_backtest.py \
  --base-url http://localhost:8000 \
  --symbol BTCUSD \
  --lookback-days 7
```

The helper saves a timestamped JSON response under
`research/backtests/`, for example:
`research/backtests/btcusd_7d_20260907T120000Z.json`.

For each saved run, record the actual data ranges and warnings, then review the
`signal_flow` diagnostics and summary fields together. This workflow is for
research logging and reproducibility only; it does not make live trading
decisions or modify live data.

### Known limitations and next steps

- Kraken and Yahoo may return less history than requested, especially for
  intraday candles; reports expose the actual range and warnings.
- OHLC candles do not provide intrabar ordering, so ambiguous events use the
  documented conservative rules.
- There is no tick-level or intra-candle fill modelling.
- Multi-timeframe and multi-strategy backtests are not supported yet.
- Calmar, Monte Carlo, Sharpe, regime, safety, and approval metrics are not
  implemented.
- There is no frontend backtest analytics page yet.
- Safe future research work could include broader multi-symbol stress tests,
  controlled parameter sweeps, or explicit regime tagging after this base engine
  is reviewed further.

### Pre-Trade Risk Guard (Read-Only)

The risk engine evaluates whether a proposed trade is safe to execute before any
live order is placed. It is **read-only**: it evaluates and logs a decision and
never places an order or mutates trading state.

#### Endpoints

```bash
# Pre-trade risk check
POST /api/trading/risk-check

{
  "symbol": "BTCUSD",
  "proposed_risk_percent": 0.5,
  "equity_usd": 10000,
  "current_allocated_risk_percent": 0.0
}
```

Response:

```json
{
  "allowed": true,
  "reason": "risk_check_passed",
  "daily_realized_pnl_usd": 0.0,
  "allocated_open_risk_percent": 0.0,
  "open_positions_for_symbol": 0
}
```

Possible `reason` values:
- `risk_check_passed` — safe to proceed
- `daily_loss_limit_exceeded` — today's losses hit the daily cap
- `max_concurrent_open_risk_exceeded` — open positions use too much risk
- `max_open_positions_per_symbol_exceeded` — symbol already has max open trades
- `invalid_risk_input` — negative equity or risk percent

#### Configuration (env vars)

| Variable | Default | Description |
|----------|---------|-------------|
| `MAX_DAILY_LOSS_PERCENT` | 2.0 | Block new trades if today's loss exceeds this % of equity |
| `MAX_CONCURRENT_OPEN_RISK_PERCENT` | 2.0 | Total allocated open risk must stay under this % of equity |
| `MAX_OPEN_POSITIONS_PER_SYMBOL` | 1 | Max open simulated positions per symbol |

These limits are enforced before any future live-order execution path is
reached. The backtest engine and live SMC scanner do not call this endpoint
and are unaffected by it.

#### Architecture notes

- Risk is evaluated from persisted `Trade` rows in the database — no external
  state or broker connection required.
- `current_allocated_risk_percent` is passed by the caller to reflect in-flight
  positions not yet persisted to the database.
- Each check is logged as a structured `flow.trading.risk` event with the
  decision reason and risk snapshot.

### Backend Requirements

```env
# Database
DATABASE_URL=postgresql://flowhub:flowhub_password@localhost:5432/flowhub
REDIS_URL=redis://localhost:6379

# AI (OpenRouter API for FLOW)
OPENROUTER_API_KEY=your_openrouter_api_key

# Job APIs
ADZUNA_APP_ID=your_adzuna_app_id
ADZUNA_API_KEY=your_adzuna_api_key
REED_API_KEY=your_reed_api_key

# Optional - Twelve Data for stocks/forex (backend only, no trading)
TWELVE_DATA_API_KEY=optional

# App
SECRET_KEY=your-secret-key
DEBUG=true
```

## Deployment

### Private Oracle Cloud deployment

The production deployment is designed for an ARM64 Oracle VM behind Tailscale,
not a public IP or public DNS. Follow [`docs/cloud-deployment.md`](docs/cloud-deployment.md)
for host provisioning, GitHub environment settings, private HTTPS setup, backup
and migration safeguards. Do not expose this unauthenticated application publicly.

## License

MIT