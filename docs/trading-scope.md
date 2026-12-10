# FLOW Hub — Trading Scope (Signals and Paper Trading)

**Date:** 2026-12-09

## 1. What FLOW Hub is

FLOW Hub currently computes and displays research alerts and records outcomes.
The owner has authorized an AlgoBars integration for live market data and
paper-trading services. That integration is not connected yet; current
execution remains disabled.

Research freeze status and strategy verdicts live in `docs/research-status.md`;
this file defines the *platform scope*.

## 2. Explicit non-goals (frozen / out of scope)

- ❌ Live-capital trading or orders to a live broker/exchange account.
- ❌ Autonomous execution with real money.
- ❌ Live broker or exchange credentials.
- ❌ Prop-firm evaluation.
- ❌ Presenting any strategy as profitable or live-ready.
- ❌ Claiming backtests imply future performance.

AlgoBars paper trading is in scope only against a confirmed practice/sandbox
service. It must remain separately configured and disabled by default; live
broker execution is not authorized by this decision.

## 3. Current capabilities and authorized next integration

| Feature | Description | Live? |
|---|---|---|
| SMC scan (15 min) | Fetches public OHLC and creates pending alerts with cooldown + duplicate guard | No — alerts only |
| Signal list / outcome tracking | View signals, record manual outcome (won/lost/expired/cancelled) | No — records only |
| Backtest engine | In-memory, chronological, read-only historical simulation | No — research only |
| Pre-trade risk guard | Read-only evaluation of a proposed trade's risk | No — evaluates, never sends |
| OHLC / price endpoints | Public market data display | No — data only |
| AlgoBars market data | Authorized provider for live market data; provider interface and account access still need verification | Not connected |
| AlgoBars paper trading | Authorized for practice-account testing only; the provider's API workflow is not yet verified | Not connected |

Until the AlgoBars practice integration is verified and implemented, all
trading-domain code remains **read-only or record-only**. No live order path
is authorized or should be added.

## 4. UI status vocabulary

The UI uses these statuses so nothing is ever misrepresented as live-ready:

- `RESEARCH_ONLY` — candidate under research; not validated for any use.
- `REJECTED` — failed extended-data validation.
- `PAPER_ONLY` — paper/alert record for audit; no capital involved.
- `NO_VALIDATED_EDGE` — no validated advantage; platform-wide banner.

The Trading page renders the freeze banner and labels every signal
"alerts-only, not financial advice".

## 5. Data provenance rules

- Current OHLC comes from public endpoints (Kraken and Yahoo Finance).
- AlgoBars data must be explicitly identified as its source and must not be
  silently substituted with stale or differently sourced prices.
- Research datasets in `backend/data/` are sealed while frozen.
- Reports are append-only; failed experiments are never deleted.
- Paper-trade records must identify the practice provider and remain separate
  from live-account activity.
- Any future live-trading capability would require a separate explicit
  authorization and trading-scope review; it is not part of this integration.

## 6. Owner decision

The owner has explicitly authorized AlgoBars live market-data ingestion and
AlgoBars paper trading. Implementation must verify the provider's supported
API and practice-account workflow first; this authorization does not extend to
live execution.