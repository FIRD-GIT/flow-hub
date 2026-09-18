# Backtesting Research Integrity — Gap Analysis & Implementation Plan

Status: **PROPOSAL — nothing in this document is implemented yet.**
Scope: research/paper only. **No broker connection, no live trading, no live
deployment is proposed or enabled by anything in this plan.**

Educational references consulted (principles only, no code copied, no
profitability claims made about any example):

1. `hudson-and-thames/backtest_tutorial` — backtesting protocol, causality in
   experiment design, transaction-cost tutorials, "what not to do".
2. `kernc/backtesting.py` — framework design: explicit strategy definition,
   strict OHLC bar semantics, trade ledger, built-in parameter optimisation
   with heat-map output (design reference only, not adopted code).
3. `traderscasa.com/backtesting-spreadsheet` — manual-log discipline: define
   rules before testing, log every trade (including losers), R-multiple
   normalisation, expectancy/profit-factor/max-consecutive-loss/drawdown
   metrics, sample-size guidance before drawing conclusions.

---

## 0. Current architecture map (what exists and where)

FLOW Hub already has a fairly complete research spine:

| Concern | Current implementation |
|---|---|
| Chronological splits | `data_splitter.py` (`split_chronological`, dev/val/holdout, `INSUFFICIENT_DATA` guard, quality warnings) |
| Signal families (deterministic, past-only) | `research_strategies.py` (5 families) + `strategy_families.py` (SMC engine families) |
| Indicators (past-only) | `strategy_indicators.py` (EMA/ATR/RSI/`atr_tail`/`trend_proxy`) |
| Backtest runner | `research_runner.py` — next-bar fills, gap-through rejection, cost-efficiency gate, single-position, end-of-data close |
| Cost model | `cost_model.py` — per-instrument profiles, per-side spread/slippage/commission, financing bps, stress scenarios, documented double-count fix |
| Position sizing | `position_sizing.py` — risk %, lot constraints, stop-distance validation |
| Monte Carlo | `monte_carlo.py` — trade-order permutation + bootstrap, seeded |
| Walk-forward | `backtest_engine.py::run_walk_forward_windows` + `audit.py::run_walk_forward_windows2` |
| Trade-level audit | `audit.py` — `AuditedTrade` ledger, equity verification, cost decomposition, overlap & lookahead counters, `full_audit2` |
| Strategy registry | `research_registry.py` — versioned entries, `config_hash`, status state machine |
| Rejection catalogue | `backend/reports/rejected_catalogue.json` + `record_rejection.py` |
| Data loaders | `hf_data_loader.py` (XAUUSD 1m via HF), local CSVs, `backtest_cli.py` loader/resampler |
| CLI | `backend/backtest_cli.py` — config-driven, dev/val/holdout, cost scenarios, JSON reports |
| Tests | 27 test modules incl. no-look-ahead, end-of-data, sensitivity, walk-forward, audit regression |
| Governance | README freeze banner, `docs/research-status.md`, `docs/trading-scope.md` |

---

## 1. Gap analysis (principle by principle)

Legend: **SOLID** / **PARTIAL** / **MISSING**.

### 1.1 Deterministic strategy rules — SOLID (mostly)
Rules are explicit, code-level, config-driven. Gaps: some defaults live in
`getattr` fallbacks rather than one canonical config source; two parallel
engines (`backtest_engine.py` SMC families vs `research_runner.py` research
families) with different config conventions.

### 1.2 No look-ahead bias — SOLID (mostly)
Signals use `history = df.iloc[:i]` (strictly past), fills on next bar,
`atr_tail` bounded but numerically identical. `audit.py` counts
`lookahead_violations`. Gap: no regression test that mechanically asserts
`entry_timestamp > signal_timestamp` for every family end-to-end, and nothing
stops a future strategy from using `close.shift(-1)` — a lint-style guard
test would catch it.

### 1.3 No survivorship bias — PARTIAL
Not directly applicable to XAUUSD/US30/US100 CFDs (single continuous
instruments, no constituent churn). But: data providers can retro-correct
history (adjusted closes), and there is no data snapshot provenance — you
cannot prove today's CSV equals the one a past backtest used. Gap: record
dataset hash + fetch date per run.

### 1.4 Correct signal timing & execution delay — SOLID (mostly)
Next-bar fill, gap-through rejection, same-candle TP/SL rule ("lost"
conservative). Gaps: stop exits apply flat slippage points rather than
slippage beyond the stop level; ORB/session boundaries assume UTC without
DST awareness for US100 — acceptable for consistency but must be documented
per symbol.

### 1.5 Realistic spread/slippage/commission/financing — SOLID (mostly)
Per-side accounting fix is documented and implemented. Gaps: the default
`XAUUSD` profile (16 pts RT) is far from realistic and silently zeroed out
5m backtests until the `cost_profile` override was added; there is **no US100
profile at all** in `DEFAULT_PROFILES` (US100 backtests raise today);
financing exists as a bps field but is not time-weighted per overnight hold
in the research runner.

### 1.6 Train/in-sample vs holdout separation — SOLID split, LEAKY usage
`data_splitter.py` is chronological with guards. Gap: the holdout is **not
access-controlled** — `run_atr_opt*.py` evaluate holdout per parameter
combination during search. That is the single biggest methodological leak.

### 1.7 Walk-forward validation — PARTIAL
Two implementations exist but are evaluation-only windows (no per-window
re-fitting; the code acknowledges SMC has no fitted params). No anchored /
rolling re-optimisation walk-forward for parametric families, and no
aggregate walk-forward efficiency (WFE = OOS/IS) metric.

### 1.8 Sensitivity analysis — PARTIAL
`test_backtest_sensitivity.py` covers engine assumptions. Gap: no systematic
parameter-perturbation report (e.g. ±20% around each parameter, plateau vs
spike detection) emitted per candidate.

### 1.9 Parameter stability — MISSING
No metric compares neighbouring-parameter performance (neighbour score /
plateau ratio). Optimisers pick the best single combo with no stability
requirement.

### 1.10 Monte Carlo trade-order & resampling — SOLID core, not integrated
Both methods exist, seeded, with percentile outputs. Gaps: not run
automatically in CLI reports; no block bootstrap preserving autocorrelation;
MC results not wired into registry promotion gates.

### 1.11 Benchmark comparison — MISSING
No benchmark leg anywhere (buy-and-hold of the same instrument, or risk-free
reference). "Beat nothing" cannot currently be detected.

### 1.12 Trade-level auditability — SOLID (mostly)
`AuditedTrade` + `full_audit2` + per-trade CSVs under
`reports/audit_artifacts/`. Gaps: audit is runner-coupled (module-level
`INITIAL_EQUITY`, US30-hardcoded `InstrumentSpec.us30()` in `full_audit2`);
not exposed through the registry or API.

### 1.13 Reproducible configuration — PARTIAL
`config_hash` exists in the registry and `backtest_cli.py` writes a meta
block. Gap: no single run manifest combining config + data hash + code
version (git SHA) + library versions + seed; reports are not registered in
the registry.

### 1.14 Versioned artefacts — PARTIAL
Registry versions strategies; audit_artifact directories are hand-named
(e.g. `ssrn_atr_breakout_us30_v1`). Gap: no enforced naming convention with
auto-increment, no immutability check.

### 1.15 Rejection of overfit/unstable strategies — PARTIAL
Rejection catalogue exists and is actively used. Gap: no quantitative
promotion gates (WFE, MC drawdown limit, param-stability threshold) wired
into `VALID_TRANSITIONS`; promotion is manual with no recorded criteria.

### 1.16 Data completeness — MISSING (blocking)
`US100_1h.csv` does not exist; `DEFAULT_PROFILES` has no US100 entry;
`schemas/backtest.py` does not list US100. The system cannot yet get all
information needed for US100. Public Hugging Face dataset searches
(Dukascopy mirrors, NASDAQ-100 sets) found no US100/NDX 1h OHLCV suitable
for CFD backtests — acquisition must be via Dukascopy's own public data
tools or an equivalent provider export.

---

## 2. Proposed implementation plan (ordered, additive, no rewrites)

**Phase 0 — Data foundation (fixes the US100 gap first)**
- P0.1 New `backend/scripts/fetch_dukascopy.py`: deterministic downloader for
  Dukascopy public tick/candle data, aggregated to 1h, writing
  `data/dukascopy/US100_1h.csv` plus a `US100_1h.meta.json` sidecar
  (source URL, fetch date, row count, sha256). If Dukascopy access is
  unavailable from this environment, fall back to Stooq `^NDX` or a
  user-supplied broker export using the same manifest. Public HF datasets
  checked (Dukascopy mirrors, NASDAQ-100 sets) do not currently contain a
  US100/NDX 1h OHLCV table suitable for CFD backtests.
- P0.2 Add a `US100` profile to `DEFAULT_PROFILES` (indicative spread ~1-2
  pts, slippage ~0.3, financing ~2.5 bps, point_value 1.0 — each value must
  be verified against a named broker table before use and documented in the
  profile comment).
- P0.3 Document the fetch step in `docs/` data instructions; keep the CLI's
  `FileNotFoundError` behaviour as the missing-data guard.

**Phase 1 — Make the holdout untouchable during search**
- P1.1 Extend `data_splitter.py` with holdout-lock semantics: splits expose
  `.development` and `.validation` freely, while `.holdout` raises unless
  `unlock_holdout=True` is passed explicitly at the evaluation call site
  (used exactly once per candidate, post-search).
- P1.2 Refactor `run_atr_opt.py`, `run_atr_opt_gen.py` and
  `run_atr_optimizer.py` to search on dev, select on val, and only then
  unlock holdout for the single finalist. These scripts currently evaluate
  holdout per parameter combination during the search.

**Phase 2 — Parameter stability + sensitivity reports**
- P2.1 New `app/services/parameter_stability.py`: given a parameter grid x
  segment-metric matrix, compute neighbour score (mean metric of ±1-step
  neighbours / centre), plateau ratio, and per-parameter sensitivity slope;
  emit `sensitivity.json` per candidate.
- P2.2 New `app/services/walk_forward.py` consolidating the two existing
  walk-forward variants: anchored windows, per-window re-fit for parametric
  families, aggregate WFE (sum OOS net / sum IS net) and window consistency
  (% profitable windows).

**Phase 3 — Benchmarks & Monte Carlo integration**
- P3.1 New `app/services/benchmark.py`: buy-and-hold of the same instrument
  over the identical segment (same costs on entry/exit, same point value)
  plus a risk-free reference; store alpha (optionally per unit of max
  drawdown) in results.
- P3.2 Auto-run Monte Carlo (both methods, seeded) inside `backtest_cli.py`
  reports and the SSRN audit flow; gate promotion on `p95_max_drawdown`
  and `prob_negative_terminal` thresholds.

**Phase 4 — Reproducibility manifests & artefact versioning**
- P4.1 New `app/services/run_manifest.py`: builds a single manifest
  combining config, config hash, data file + sha256, git SHA when available,
  Python/library versions, seed, and generation time; every report JSON
  embeds it; artefact directories follow
  `{family}_{symbol}_{tf}_v{N}` with N auto-incremented.
- P4.2 Registry integration: `backtest_cli.py` registers each completed run
  in `StrategyRegistry` (status driven by gates) instead of writing bare
  JSON only.

**Phase 5 — Quantitative promotion gates**
- P5.1 New `app/services/promotion_gates.py`: explicit, versioned thresholds
  (minimum trades per segment, WFE floor, net profit-factor floor on val and
  holdout, neighbour-score floor, MC p95 drawdown ceiling, benchmark alpha
  floor). `update_status` accepts a `gate_report` and requires it for
  `walk_forward_tested` and beyond.
- P5.2 Extend `record_rejection.py` to record which specific gate failed.

**Phase 6 — Look-ahead regression harness**
- P6.1 New `tests/test_no_lookahead_families.py`: for each family, run on
  full data and on a truncated version (last 20% removed); assert the
  shared signal prefix is identical (truncation invariance), and assert
  `entry_timestamp > signal_timestamp` for all trades via `full_audit2`.
- P6.2 New `tests/test_cost_accounting_us100.py`: a synthetic zero-move
  round trip must lose exactly
  `round_trip_points_cost * point_value * size + commission` on US100.

All phases preserve the existing freeze: statuses stay `RESEARCH_ONLY`;
`paper_ready` remains a paper designation; no execution path is added.

---

## 3. Files that would need changing / creating

**Create**
- `backend/scripts/fetch_dukascopy.py` (P0.1)
- `backend/app/services/parameter_stability.py` (P2.1)
- `backend/app/services/walk_forward.py` (P2.2)
- `backend/app/services/benchmark.py` (P3.1)
- `backend/app/services/run_manifest.py` (P4.1)
- `backend/app/services/promotion_gates.py` (P5.1)
- `backend/tests/test_no_lookahead_families.py` (P6.1)
- `backend/tests/test_cost_accounting_us100.py` (P6.2)
- `data/dukascopy/US100_1h.csv` + `.meta.json` (generated, P0.1)

**Modify**
- `backend/app/services/cost_model.py` — add US100 profile (P0.2)
- `backend/app/services/data_splitter.py` — holdout lock (P1.1)
- `backend/run_atr_opt.py`, `backend/run_atr_opt_gen.py`, `backend/run_atr_optimizer.py` — stop per-combo holdout evaluation (P1.2)
- `backend/backtest_cli.py` — MC auto-run, manifest embedding, registry write (P3.2, P4.1, P4.2)
- `backend/app/services/audit.py` — parameterise symbol/equity instead of US30 constants
- `backend/app/services/research_registry.py` — gate-aware transitions (P5.1)
- `backend/record_rejection.py` — gate-failure recording (P5.2)
- `backend/app/schemas/backtest.py` — add `US100` to supported symbols (P0.2)
- `docs/research-status.md`, `docs/trading_validation.md` — document gates and data provenance

---

## 4. Test plan

1. **Unit tests (pure functions)**
   - `data_splitter`: ratio-sum validation, min-bars guards, monotonic and
     duplicate warnings, holdout lock raise/permit behaviour.
   - `parameter_stability`: hand-built matrices produce expected neighbour
     score and plateau ratio; degenerate cases (flat surface, single point).
   - `walk_forward`: windows are strictly chronological and disjoint; no
     cross-window state leakage; per-window re-fit isolation.
   - `benchmark`: buy-and-hold PnL recomputed independently; alpha sign is
     correct on synthetic uptrend and downtrend fixtures.
   - `run_manifest`: identical inputs produce identical hash; changing one
     data byte changes the hash.
   - `promotion_gates`: each threshold flips the verdict exactly at its
     boundary (inclusive vs exclusive pinned by test).
2. **Property / invariance tests**
   - Truncation invariance for all 5 research families (no look-ahead).
   - Zero-cost, zero-move round trip returns exactly 0 gross PnL and the
     exact expected cost deduction for XAUUSD, US30, and US100.
   - Seeded Monte Carlo reproducibility: same seed, identical percentiles.
3. **Integration tests**
   - `backtest_cli.py` end-to-end on XAUUSD 5m (bounded `--rows`/`--limit`)
     produces a report containing the manifest, MC block, benchmark alpha,
     and a registry entry with `config_hash`.
   - US100 path: with the fetched CSV present, a complete run succeeds;
     without it, a clear `FileNotFoundError` is raised.
   - Optimiser scripts: holdout is untouched during the search and touched
     exactly once after selection.
4. **Regression suite**
   - Run the full existing `pytest -q` suite; especially
     `test_audit_regression*`, `test_walk_forward*`, and
     `test_backtest_no_edge` must remain green.
5. **Data validation**
   - New CSV passes `data_quality_report` (no OHLC inconsistencies, gaps
     reported), row count is plausible for the claimed date range, and the
     sha256 in the meta file matches the CSV.

---

## 5. Risks & possible false positives

**Risks**
- R1 Holdout contamination has already occurred in past optimiser runs;
  historical reports must be treated as burned and re-validated under the
  new lock.
- R2 Dukascopy download availability and rate limits; index CFD history may
  need stitching. CFD feeds do not include futures contract rolls, which is
  correct for CFD backtests but means the data is not futures data — this
  distinction must be documented.
- R3 US100 cost assumptions are estimates. A wrong point_value or spread
  skews every result. Mitigation: require a named broker-table citation in
  the profile comment and run base/25/50/severe cost stress before any
  promotion.
- R4 Two engines remain (SMC engine vs research runner). Consolidating
  walk-forward into one module must not silently change either engine's
  numbers; keep both outputs comparable and assert equality on shared cases.
- R5 Stricter gates could reject every candidate again (the current catalogue
  is already all rejections). That is the correct outcome if true, but
  thresholds must be calibrated and versioned so each rejection is
  explainable.
- R6 Hashing multi-GB CSVs is slow. Hash once at fetch time, store in the
  meta sidecar, and only re-hash on an explicit `--verify-data` flag.

**Possible false positives / negatives**
- FP1 Neighbour-score stability can reward flat-but-mediocre surfaces and
  punish sharp-but-real edges (e.g. session-driven ORB). Treat stability as
  a flag, not a verdict, and combine it with economic rationale.
- FP2 Buy-and-hold on a strongly trending instrument (US30 since 2013) makes
  most intraday systems look bad on raw alpha. That is informative, not a
  bug, but should also be reported risk-adjusted (e.g. alpha per unit of max
  drawdown) to avoid rejecting low-drawdown systems on alpha alone.
- FP3 Bootstrap Monte Carlo understates fat tails when the sample contains
  few large losing trades. Block bootstrap plus trade-order permutation
  reduce, but do not eliminate, this. MC percentiles are never guarantees.
- FP4 Truncation-invariance tests can false-fail on legitimately stateful,
  bounded-memory indicators if the truncation point falls inside indicator
  warm-up. Warm-up exclusion must be part of the test contract.
- FP5 A zero-move cost test can false-fail if real data contains no truly
  flat bars. Construct the zero-move bar synthetically rather than searching
  real data for one.
- FP6 A strategy that passes every gate is still not evidence of future
  profitability. Overfitting to regime, provider artefacts, or liquidity
  assumptions can survive every listed test. The freeze banner and
  `PAPER_ONLY` posture remain the final authority.

---

## 6. Explicit non-goals

- No broker API integration, no broker credential handling, no order
  placement code, and no scheduler that could act on signals.
- No adoption of third-party backtesting code; references informed design
  principles only.
- No claims that any strategy, existing or proposed, is profitable.

