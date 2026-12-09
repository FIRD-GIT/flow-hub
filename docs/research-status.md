# FLOW Hub — Trading Research Status

**Last updated:** 2026-09-11 · **State: FROZEN**

> ## `Trading strategy discovery is paused.`
> ## `No strategy is approved for live or manual capital use.`
> ## `No prop-firm evaluation is approved.`
> ## `FLOW Hub remains a research and paper-signal platform.`

**Owner-authorized scope update:** macro evidence ingestion and non-actionable
paper-research briefs may proceed. This supersedes the freeze only for this
evidence/context work; the historical strategy verdicts below remain unchanged.
No live, funded-account, or prop-firm trading is authorized.

## 1. Why this exists

A multi-cycle research programme (Cycles 0–10) evaluated several strategy families
against extended US30/XAU and crypto datasets. The programme concluded with a
final forward-readiness gate. The summary below is a **status record** — the full
evidence lives in the immutable reports listed in §3 and is never to be deleted or
rewritten.

## 2. Current strategy verdicts (no candidate passed the gate)

| Family | Verdict | Best evidence location |
|---|---|---|
| Bot 1 — SMC | **REJECTED** (small-sample illusion; cost drag; PF 10.5 → 0.94 on extended data; 6/12 windows profitable but too small to cover costs) | `reports/flow_edge_cycle_1_failure_analysis.md`, `reports/flow_edge_failure_attribution.json` |
| Bot 2 — Trend breakout | **REJECTED** (0–1 profitable windows on extended US30/XAU; heavy turnover) | `reports/flow_edge_failure_attribution.json` |
| HTF trend + pullback | **REJECTED** (pooled-proxy ≤0.16) | `reports/flow_edge_cycle_5_exploration.json` |
| Opening-range breakout | **REJECTED** (pooled-proxy 0.58; holdout negative) | `reports/flow_edge_cycle_6_walkforward.json` |
| Volatility momentum | **REJECTED** (0/12 US30 windows positive) | `reports/flow_edge_cycle_7_robustness.json` |
| RSI mean-reversion + trend gate | **REJECTED** (0/12 US30 windows positive; PF 0.45) | `reports/flow_edge_cycle_8_prop_validation.json` |
| **Final gate** | **No candidate passed.** `PAPER_FORWARD_CANDIDATE`: none; `RESEARCH_ONLY` / `REJECTED` only. | `reports/flow_edge_cycle_9_holdout.json`, `reports/flow_edge_cycle_10_forward_readiness.md` |

The failure-attribution report names the confirmed primary causes: **weak signal**,
**cost drag**, **overfitting/small-sample selection**, and **regime sensitivity**.

## 3. Evidence (immutable — do not edit or delete)

- `reports/flow_edge_cycle_{0..10}_*` — cycle reports (markdown, JSON, CSV)
- `reports/flow_edge_failure_attribution.json`
- `reports/flow_edge_data_manifest.json`
- `reports/BOT1_VS_BOT2_PROFITABILITY_REPORT.md`
- `research/backtests/*.json` — historical backtest results
- `backend/data/` — extended XAU/US30/crypto datasets (sealed during the programme)

## 4. What must not happen while frozen

- ❌ Adding a new strategy (Bot 3+) or tuning Bot 1/Bot 2 for performance.
- ❌ New parameter sweeps, market-data acquisition for strategy research, or
  profitability experiments.
- ❌ Claiming any instrument or strategy is profitable.
- ❌ Starting live or manual trading.
- ❌ Starting a prop-firm evaluation.
- ❌ Adding broker order execution or autonomous execution.
- ❌ Changing sealed validation datasets or deleting failed reports.

## 5. What is allowed

- ✅ Fixing software defects, preserving stability, improving reporting/validation
  **without changing trading behaviour** (if a change could alter strategy results,
  record it as deferred instead).
- ✅ Operating the non-trading application (jobs, health, flow, discovery, emails).
- ✅ Viewing/manual-outcome-tracking of existing paper signals (alerts only).

## 6. How to resume later

1. Read `reports/flow_edge_cycle_10_forward_readiness.md` and
   `reports/flow_edge_failure_attribution.json`.
2. Pick a *new* hypothesis addressing the confirmed failure causes (signal
   strength, cost model, turnover, sample size) — do not resurrect rejected ones.
3. Register the experiment (new cycle), run it, and write a new report alongside
   the existing evidence.
4. Re-run the final gate; only then consider `PAPER_FORWARD_CANDIDATE` — this is
   still paper status, not live approval.