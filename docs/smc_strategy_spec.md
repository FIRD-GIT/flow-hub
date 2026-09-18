# SMC Strategy Specification (pre-registered)

Research / paper-only. This document is the contract for R1-R3. It was
written BEFORE the R1 code repair and BEFORE any R3 performance run.

## 1. Market structure (`analyze_structure`, unchanged in R1)

- Swing high: `highs[i] == max(highs[i-5:i+6])` for `i` in `[5, len-6]`
  (isolated +-5-bar pivot on highs). Swing low: symmetric on lows.
- Trend: comparing the LAST 3 swing highs/lows: all-rising pair (HH AND HL)
  -> uptrend; all-falling pair (LH AND LL) -> downtrend; otherwise ranging.

## 2. Liquidity levels and sweeps (`analyze_liquidity`, REPAIRED in R1)

- Prior liquidity level for candle `i`: the highest HIGH and lowest LOW of
  the `lookback = 20` candles strictly BEFORE `i` (indices `i-20..i-1`).
  Levels use wicks (highs/lows), never closes. The evaluated candle is never
  part of its own level window.
- Bullish sweep (sell-side liquidity grab; long continuation evidence):
  `low[i] < prior_low` (wick strictly beyond the level) AND
  `close[i] > prior_low` (rejection back inside). Required: both.
- Bearish sweep (buy-side liquidity grab; short continuation evidence):
  `high[i] > prior_high` AND `close[i] < prior_high`. Required: both.
- Closes beyond the level are breakouts, NOT sweeps (no rejection -> no
  sweep). Near-misses (wick equal to the level) are not sweeps.
- `recent_sweep` = at least one qualifying sweep among the most recent
  `lookback` evaluated candles. Diagnostics keys added:
  `last_candle_bullish_sweep`, `last_candle_bearish_sweep` (newest candle).
- Defect being repaired: the old implementation defined the level from a
  window that INCLUDED the evaluated candle, making the sweep condition
  mathematically unsatisfiable (`recent_sweep` was provably always False).
- NOTE on direction mapping: `compute_bias` maps sweep counts to long/short
  bias. Whether that mapping direction is correct is NOT part of R1 (it is
  entry logic); it is hypothesis H4 in R3, tested behind the evidence gate.

## 3. Signal timing and no-look-ahead

- `analyze_liquidity`/`analyze_structure` only ever see candles the engine
  sliced as `history = frame.loc[:timestamp]` (completed candles up to and
  including the candidate candle). No future candle can contribute.
- The sweep gate is applied by `run_backtest` (not inside `build_signal`)
  so rejections are counted: `build_signal` is called with
  `require_liquidity_sweep=False` and the candidate carries
  `sweep_qualified` / `sweep_side`; with `require_liquidity_sweep=True`,
  non-qualified candidates are dropped and counted in
  `signals_rejected_by_sweep`. `build_signal`'s own flag/behaviour is
  preserved for other callers.

## 4. Signal geometry (`build_signal`, parameterised in R3)

- Entry = last completed close. Long: SL = entry*(1-sl_pct), TP =
  entry*(1+tp_pct); short mirrored. Baseline (frozen for Stage 4): sl_pct
  0.5%, tp_pct 2.0% (4:1 payoff, breakeven win rate ~22% after costs).
- Cooldown 15 min between candidates per symbol; signal expiry 24 h;
  one position per symbol; risk 0.5%/trade; max 2% concurrent risk.

## 5. Exit paths (R2 inventory - exhaustive)

The engine has exactly these exit paths for FILLED positions:
`tp`, `sl`, `end_of_data` (Stage 4.0 force-close policy). There is NO
time/bar-limit exit and NO risk-based exit for open positions in the
engine; signal expiry before fill is outcome `not_triggered` (exit_reason
None). R2 must not invent reasons for paths that do not exist. H3 below
pre-registers a `time_exit` as a NEW path if the diagnostics justify it.

## 6. R3 pre-registration (written before any R3 performance run)

- Data (XAUUSD 15m, Yahoo GC=F, 60 days, UTC naive), chronological:
  - IN-SAMPLE (exploratory, the ONLY period touched in R3): first 50% bars.
  - VALIDATION: next 25% bars - untouched until R4.
  - HELD-OUT: last 25% bars - untouched until R4.
- Costs: identical to the failed Stage 4 baseline (fee 0.10%/side,
  slippage 0.05%/side, always adverse). No relaxation permitted.
- H1 - repaired sweep filter improves entry quality. Mechanism: sweeps mark
  stop-hunt exhaustion; requiring one should raise win rate/expectancy by
  removing non-exhaustion entries. Matrix: require OFF vs ON (2 runs).
- H2 - payoff geometry mismatched to 15m bars. Mechanism: 2% targets are
  rarely reached intraday (see R2 exit breakdown), so realised wins are
  rare relative to the required >22% rate. Matrix: tp_pct in
  {2.0% (baseline), 1.0%, 0.5%} with sl_pct fixed 0.5% (3 runs);
  breakeven win rates ~21.5% / ~35.4% / ~52.6% after costs.
- H3 - time-exit policy. Mechanism: deterministic 24h time exit (96 bars)
  converts open-at-end lottery into fixed-horizon exits, reducing exposure
  without changing entry logic. Matrix: position_max_bars in {None, 96}
  (2 runs); new exit_reason `time_exit`.
- H4 - sweep-direction mapping. Mechanism: the existing dormant mapping
  (sell-side spring -> short) may be inverted vs conventional SMC; test both
  directions. Matrix: mapping as-is vs inverted (2 runs).
- Metrics recorded per run: trades, win rate, avg win/loss, expectancy,
  profit factor, net PnL, max drawdown, exposure, loss streak, exit-reason
  breakdown, long/short split, sweep-qualified split where relevant.
- Rejection criteria (any one rejects): negative after costs; improvement
  confined to one narrow parameter value; < 30 trades; materially worse
  drawdown without offsetting benefit; mechanism not explainable; any cost
  relaxation.
- Promotion: PROMISING requires positive cost-adjusted in-sample expectancy
  vs baseline, PF > 1, >= 30 trades, plausible mechanism, no fragility.
  Otherwise NO PROMISING HYPOTHESIS -> stop, no Stage 5.
