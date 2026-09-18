# Trading System Validation Log

Research / paper-only. Nothing in this file approves live trading.
Past performance does not predict future performance.

## Baseline record (Stage 4 entry point) — recorded before Stage 4 code changes

- Recorded: 2026-09-08, repo state after Stage 3A.
- Strategy: SMC alerts-only (`backend/app/services/smc_analysis.py`) —
  swing-structure trend + 20-bar liquidity sweep bias; entry = last close;
  long: SL −0.5% / TP +2%; short: SL +0.5% / TP −2% (fixed 4:1 geometry);
  confidence 0.5–0.6 (cosmetic only). **No fitted/optimised parameters.**
- Engine: `backend/app/services/backtest_engine.py` — chronological,
  no-look-ahead, fresh state per run; same-candle TP/SL → conservative
  "lost" (Stage 1 flags, defaults); costs: fee 0.10%/side,
  slippage 0.05%/side (`fixed_bps`), always-adverse fills.
- Config: initial 10,000 USD, risk 0.5%/trade, max 2.0% concurrent risk,
  cooldown 15 min, expiry 24 h, timeframe 15m only.
- Test suite at baseline: **78 passed, 1 warning** (warning is third-party
  starlette testclient deprecation).
- Available data (provenance):
  - BTCUSD/ETHUSD: Kraken public OHLC, last 720×15m (~7.5 days), UTC naive.
  - XAUUSD/EURUSD: Yahoo Finance public 15m, up to 60 days (GC=F / EURUSD=X),
    UTC naive, futures/forex session gaps.
  - No local raw OHLC archives; 24 historical JSON reports in
    `research/backtests/` (windows 2026-08-31 .. 2026-09-07).
- Historical results already on record (Phase 0 inventory, 15m, same cost
  model):
  - BTCUSD: 182 trades, net −2,584 USD.
  - ETHUSD: 68 trades, net −1,482 USD.
  - XAUUSD: 54 trades, net +14 USD.
  - EURUSD: 0 trades (strategy generates no signals on it).
  - Fresh 7d BTCUSD (risk 0.5%, cooldown 15m): 14 trades, 14.3% win,
    −552.90 USD, fees 250.09 USD, max drawdown 6.29%.
  - Stage 3A live hold-out (BTCUSD, 0.7 split): in-sample 13 trades /
    15.4% win / −37.20 avg; out-of-sample 2 trades / 0% / −72.46 avg
    (OOS sample far too small to conclude anything).
- Prior expectations: on zero-drift random paths the engine produces
  ≈20% win rate and negative expectancy after costs (Stage 2 no-edge
  tests). Breakeven win rate at the 4:1 payoff with current costs is
  ≈21–22%, so the strategy must beat ~22% win rate to be viable.
- Sufficiency assessment for multi-window testing:
  - BTCUSD (720 bars): marginal — ≤4 windows, ~10–25 trades each;
    results must be labelled low-power.
  - XAUUSD (60 days): adequate for window-level structure (expected few
    hundred trades).
  - EURUSD: excluded (no signals).
  - Verdict: a meaningful multi-window evaluation is possible for XAUUSD;
    BTCUSD is directional evidence only.

## Stage 4 — Multi-window robustness validation (completed 2026-09-08)

Artifacts: `reports/stage4_xauusd_20260908T134102Z.json`,
`reports/stage4_btcusd_20260908T134138Z.json`. Evaluator:
`run_walk_forward_windows()` in `backend/app/services/backtest_engine.py`
(tests: `backend/tests/test_walk_forward_windows.py`, 4/4 passing; full suite
82 passed, 1 third-party warning).

### XAUUSD, 60 days, 4,549 bars, 15m (Yahoo GC=F, UTC naive)

- Baseline (33 trades): net **−791.22 USD**, win **21.21%** (breakeven ≈ 22%),
  PF **0.558**, avg win +142.76 / avg loss −68.87, expectancy −23.98/trade,
  max 12 consecutive losses, exposure 34.5%, maxDD 12.82%,
  ex-top-3-winners −1,231.04. Long 14 (−324.23), short 19 (−466.99).
- Walk-forward (6 windows, 86 trades): AGG net **−2,088.79**, pooled win
  **20.9%**, PF **0.571**, **4/6 windows negative** (worst −964.64); the two
  positive windows (+28.75, +487.14) do not offset the aggregate.
- Sensitivity: risk 0.25/0.50/1.00 → −400/−791/−1,545 (linear sizing, no
  setting positive); cooldown 60m → −723.70; `require_liquidity_sweep=True`
  → **0 trades** (the sweep condition never coincides with signal generation
  on this data — concrete strategy-defect lead).
- Stress (fee 0.10→0.30%, slip 0.05→0.20%): PF 0.558 → 0.171, net strictly
  deteriorating; already negative at the lowest tested costs.

### BTCUSD, 720 bars, 15m (Kraken XBTUSD, UTC naive) — LOW-POWER SAMPLE

- Baseline (14 trades): net **−552.77**, win **14.29%**, PF **0.357**,
  exposure **77.4%**, max 8 consecutive losses, ex-top-3 −790.60.
  Long 11 (−562.34), short 3 (+9.57).
- Walk-forward (4 windows, 17 trades): AGG **−548.66**, pooled 17.6%,
  PF 0.458, **3/4 negative**; the sole positive window has 1 trade.
- Stress: PF 0.357 → 0.115, monotonic deterioration.
- Note: independent windows re-arm signals at boundaries (86 vs 33 trades
  on XAUUSD) — an artifact of fresh-state windows, documented.

### Cross-checks

- Phase 0 historical inventory (same engine/costs): BTCUSD 182 trades
  −2,584; ETHUSD 68 trades −1,482; XAUUSD 54 trades +14; total ≈ −4,052.
- Stage 2 no-edge tests: on zero-drift random paths the engine yields
  ≈20% win rate and negative expectancy. The strategy's realised win rates
  (14–21%) sit at or below that random-data level.

### Stage 4 promotion gate — verdict

| Criterion | Evidence | Verdict |
|---|---|---|
| Engine correctness / data protocol passing | 82 tests green; Stages 0–3A | PASS |
| No leakage / look-ahead / repainting | Phase 1 leakage tests; Stage 2 no-edge | PASS |
| **Positive after conservative costs** | Net negative on XAUUSD (−791), BTCUSD (−553), walk-forward aggregates (−2,089 / −549), Phase 0 inventory (≈ −4,052) | **FAIL** |
| Held-out consistent with in-sample | Consistently negative in both — no inconsistency | PASS (moot) |
| **Walk-forward not persistently negative** | 4/6 and 3/4 windows negative; positives too small to offset | **FAIL** |
| Sensitivity not dependent on one precise setting | Linear/flat responses; no positive setting exists | PASS (moot) |
| **Stress does not remove apparent edge** | There is no apparent edge; PF < 1 everywhere, worse under stress | **FAIL** |
| Drawdown / exposure / streaks measured | 12.82% maxDD, 34.5–77.4% exposure, 12-loss streak, ex-top-3 worse | PASS |
| Sample sufficiency for the claim | 119 fresh + 304 historical trades — sufficient for the negative conclusion | PASS |
| Limitations + past-performance disclaimer recorded | This file | PASS |

**Verdict: FAILED** — the strategy is net-negative after conservative costs
across every instrument, window, and cost level tested, with win rates at or
below the random-data baseline. This is a strategy-evidence failure, not an
engine-correctness failure: the engine is validated, but it validates that
the current strategy has no demonstrated edge.

**Next highest-value research steps (in order):**
1. Investigate the sweep-condition defect: `require_liquidity_sweep=True`
   yields zero trades, and `recent_sweep` almost never coincides with
   signals — audit `analyze_liquidity()` (its support/resistance definition
   uses the *sorted extremes of the last 20 bars*, which a sweep nearly
   always exceeds by construction; the close-back-inside test may be
   inverted or too strict).
2. Add exit diagnostics (exit_reason: tp/sl/expiry) to the ledger — exposure
   of 77% on BTCUSD suggests positions are expiring rather than hitting TP.
3. Re-evaluate the payoff geometry: a 4:1 TP/SL ratio requires >22% wins;
   either the entry quality must rise materially or the geometry must change
   (document any hypothesis before testing).
4. Only after a documented hypothesis produces positive in-sample results:
   gather a longer history (e.g. Kraken `since` parameter, >1 year) — this
   requires approval as a larger data download.

Stage 5 (paper harness) is NOT started: the Stage 4 gate failed.

## Stage 4.0 — End-of-data accounting repair (completed 2026-09-08)

**Defect (confirmed):** positions still open after the last bar were never
appended to the trade ledger — no row, no realised P&L, no equity effect.

**Repair (`backend/app/services/backtest_engine.py`):**
- `BacktestConfig.close_positions_at_end: bool = True` (conservative default;
  `False` preserves the historical vanishing behaviour).
- Force-close on each open position's final available bar at its close price
  with normal adverse slippage and exit fee; `outcome`/`exit_reason` =
  `"end_of_data"`; ledger row appended; realised PnL applied to equity;
  peak/drawdown updated; final equity-curve point updated (not duplicated).
- Every ledger row now carries `exit_reason`: `"tp"` / `"sl"` / `"end_of_data"`
  / `None` (never filled).
- Win rate excludes `end_of_data` (no tp/sl verdict); realised P&L, profit
  factor, direction split, loss streaks and exposure include it (consistent
  in `_window_extras` and `scripts/run_stage4_validation.py::ledger_stats`).
- New flow/summary counter: `end_of_data_closes`.
- Tests: `backend/tests/test_end_of_data.py` (5) — long/short force-close,
  no-unaccounted-positions invariant (`executed == triggered`, every fill has
  an exit reason, ledger PnL reconciles with equity), flag-off legacy
  behaviour, tp/sl/ambiguous exit reasons. Full suite: **87 passed,
  1 third-party warning**.

### Baseline comparison (before vs after, same live data)

XAUUSD 60d baseline: trades 33 → 34 (1 end close), net −791.22 → −823.12,
win% unchanged 21.21, PF unchanged 0.558, exposure 34.51 → 34.84%.
XAUUSD walk-forward: trades 86 → 92 (6 closes), net −2,088.79 → −2,046.29,
pooled win unchanged 20.9%, PF 0.571 → 0.589, still 4/6 windows negative.
BTCUSD baseline: trades 14 → 15 (1 close), net −552.77 → −498.16 (the forced
close was in profit), exposure 77.36 → 78.47%.
BTCUSD walk-forward: trades 17 → 20 (3 closes), net −548.66 → −498.08,
PF 0.458 → 0.519, still 3/4 windows negative.

Conclusion: accurate end-of-data accounting changes headline numbers only
modestly (−$32 to +$55 per run); every aggregate remains negative and the
window structure is unchanged. The Stage 4 verdict below is re-affirmed on
corrected accounting.

## Stage 4 gate — re-applied after Stage 4.0 (2026-09-08)

- Positive after conservative costs: XAUUSD −823.12 (PF 0.558), BTCUSD
  −498.16 (PF 0.357), walk-forward −2,046.29 / −498.08 → **FAIL**.
- Walk-forward persistently negative: 4/6 and 3/4 windows negative → **FAIL**.
- Stress: PF < 1 in all cells, monotonic deterioration under higher
  fees/slippage → **FAIL** (no edge to protect).
- All other criteria unchanged from the 2026-09-08 assessment (engine
  correctness, no leakage, measured drawdown/exposure/streaks, sufficient
  sample for the negative conclusion).

**Re-affirmed verdict: FAILED.** Stage 5 remains NOT started.



## R3 — Hypothesis matrix H0 vs H1 (2026-09-08, in-sample only)

Pre-registered in `docs/smc_strategy_spec.md` (H1 = sweep OFF vs ON, on the
in-sample period only; held-out tail untouched). Zero new parameters; the only
toggle is the existing `require_liquidity_sweep` flag. Costs locked identical to
the Stage 4 baseline (fee 0.10%/side, slippage 0.05%/side, risk 0.5%/trade,
cooldown 0, expiry 48h).

Data: XAUUSD 15m (public Yahoo GC=F), in-sample = first 50% bars (2279).
Artifacts: `reports/r3_h1_xauusd_20260908T162248Z.json` (duplicate twin
`...162256Z.json` is byte-identical - same run, captured twice).

| Hypothesis | Trades | Net P&L | PF | Win % | Avg trade | Max loss streak | Verdict |
|---|---|---|---|---|---|---|---|
| H0 (sweep OFF) | 46 | -$1,778.99 | 0.336 | 13.33 | -$38.67 | 21 | REJECTED |
| H1 (sweep ON) | 45 | -$1,718.82 | 0.344 | 13.64 | -$38.20 | 20 | REJECTED |

Both variants are strongly negative after conservative costs (PF < 0.35, win
rate ~ 13%, 20-21 consecutive losses). The R1 sweep-detector repair is confirmed
effective as a mechanical fix (sweep ON now yields ~45 trades instead of 0), but
forcing the sweep does not create an edge: it removes only ~1 losing trade out
of 46 and leaves both variants deeply negative.

Per the pre-registered rejection criteria (non-positive cost-adjusted net P&L,
PF < 1.0), **both H0 and H1 are rejected.** The remaining pre-registered
hypotheses H2 (vary `tp_pct`) and H3 (time-exit `position_max_bars`) reference
parameters that do not exist in `BacktestConfig`/`build_signal`; running them
would require documented strategy-parameter exposure and is therefore deferred
behind an evidence gate. H4 (sweep direction mapping) requires a new code path
and is likewise deferred.

**Research verdict (unchanged by R3):** no credible, cost-adjusted, robust edge
has been demonstrated. Trading system remains alerts-only/paper-only;
Stage 5 paper/forward-test harness stays NOT started.


