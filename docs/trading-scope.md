# FLOW Hub — Trading Scope (Signals and Paper Trading)

**Date:** 2026-12-10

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

The provider-side AlgoBars practice API has not been verified or connected.
Flow Hub's simulated ledger is separate from any provider or broker account;
live broker execution is not authorized by this decision.

## 3. Current capabilities and authorized next integration

| Feature | Description | Live? |
|---|---|---|
| SMC scan (15 min) | Fetches public OHLC and creates pending alerts with cooldown + duplicate guard | No — alerts only |
| Signal list / outcome tracking | View signals, record manual outcome (won/lost/expired/cancelled) | No — records only |
| Backtest engine | In-memory, chronological, read-only historical simulation | No — research only |
| Pre-trade risk guard | Read-only evaluation of a proposed trade's risk | No — evaluates, never sends |
| OHLC / price endpoints | Public market data display | No — data only |
| AlgoBars webhook | Authenticated chart-alert ingestion; requires an externally reachable endpoint | Implemented; not connected |
| Flow Hub paper ledger | Fresh, direction-aligned macro context gates a simulated ledger entry; no broker order is sent | Implemented; deployment/migration pending |
| AlgoBars direct market data or paper API | No direct provider API or practice account is connected or verified | Not connected |

The webhook accepts alert prices and records them as simulated entries in
Flow Hub's `paper_trades` ledger. It does not place orders through AlgoBars or
another broker. Paper outcomes are checked against the existing Kraken/Yahoo
OHLC sources, not AlgoBars candles or Twelve Data. Twelve Data is configured
as an optional key only and is not wired into outcome tracking.

The endpoint requires `X-FlowHub-Webhook-Secret`; risk settings require the
separate `X-Paper-Risk-Token`. Both secrets must be set outside source control.
Send a stable `event_id` for reliable webhook retry deduplication; when it is
omitted, identical alert payloads are treated as the same event.
Risk defaults are 1.5% of a $10,000 simulated balance, clamped per alert to
0.25%–2.5%, with a default one-loss daily prop-eligibility tag. These tags are
simulation labels only and do not represent participation in a prop-firm
evaluation. The default contract multiplier is `1.0`, so size and risk are
simulation units, not verified broker lot sizes or account-currency values.

The cloud deployment is private behind Tailscale Serve. AlgoBars cannot reach
that private endpoint from its service. Do not expose the app publicly to make
the webhook work; an approved, narrowly scoped inbound connectivity method
must be configured before connecting the alert source.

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
- Paper-trade records must identify the alert source and remain separate from
  any live-account activity.
- Any future live-trading capability would require a separate explicit
  authorization and trading-scope review; it is not part of this integration.

## 6. Owner decision

The owner has explicitly authorized AlgoBars live market-data ingestion and
paper-only testing. The current implementation is limited to AlgoBars alert
webhooks and Flow Hub's simulated ledger. It does not verify or use an
AlgoBars direct market-data API or practice-account execution API, and this
authorization does not extend to live execution.