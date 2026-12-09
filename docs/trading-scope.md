# FLOW Hub — Trading Scope (Manual-Signal Platform)

**Date:** 2026-09-11

## 1. What FLOW Hub is

FLOW Hub is a **manual signal / research platform**. It computes and displays
alerts and paper records. **It does not trade.**

Research freeze status and strategy verdicts live in `docs/research-status.md`;
this file defines the *platform scope*.

## 2. Explicit non-goals (frozen / out of scope)

- ❌ Live trading or order execution of any kind.
- ❌ Autonomous execution.
- ❌ Broker or exchange account access/credentials.
- ❌ Prop-firm evaluation.
- ❌ Presenting any strategy as profitable or live-ready.
- ❌ Claiming backtests imply future performance.

## 3. What the platform provides (alerts-only)

| Feature | Description | Live? |
|---|---|---|
| SMC scan (15 min) | Fetches public OHLC and creates pending alerts with cooldown + duplicate guard | No — alerts only |
| Signal list / outcome tracking | View signals, record manual outcome (won/lost/expired/cancelled) | No — records only |
| Backtest engine | In-memory, chronological, read-only historical simulation | No — research only |
| Pre-trade risk guard | Read-only evaluation of a proposed trade's risk | No — evaluates, never sends |
| OHLC / price endpoints | Public market data display | No — data only |

### Owner-authorized macro research

Macro evidence ingestion and cited watch-only briefs are active research work.
This narrow scope update does not validate any strategy, create an actionable
trade alert, enable execution, or authorize live, funded, or prop-firm trading.

Everything that touches the trading domain is wired to be **read-only or
record-only**. The endpoint inventory and data flow confirm: no code path can
place an order (grep-audit in `docs/security-review.md`).

## 4. UI status vocabulary

The UI uses these statuses so nothing is ever misrepresented as live-ready:

- `RESEARCH_ONLY` — candidate under research; not validated for any use.
- `REJECTED` — failed extended-data validation.
- `PAPER_ONLY` — paper/alert record for audit; no capital involved.
- `NO_VALIDATED_EDGE` — no validated advantage; platform-wide banner.

The Trading page renders the freeze banner and labels every signal
"alerts-only, not financial advice".

## 5. Data provenance rules

- OHLC comes from public endpoints only (Kraken for BTC/ETH, Yahoo for XAU/EUR).
- Research datasets in `backend/data/` are sealed while frozen.
- Reports are append-only; failed experiments are never deleted.
- Any future live-trading capability would require explicit reversal of these
  rules by the project owner — it will not be added as part of routine work.

## 6. Owner decision

If the owner later authorises live/manual capital use, the prerequisite is a new
trading-scope review, a passing forward-readiness gate for a *new* strategy, and
this document's statuses flipped consciously — never implicitly.