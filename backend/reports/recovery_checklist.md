# Recovery Checklist

## When Python/Node Returns

### Step 1: Verify US30 data
- [ ] Check US30 1m data covers at least 2 years (currently downloading)
- [ ] Run `python backend/test_us30.py` — all tests should PASS
- [ ] Verify no timestamp parsing errors (the `unit='ms'` fix is critical)

### Step 2: Run US30 plumbing test
- [ ] `cd backend && python run_us30.py`
- [ ] Check: entries at 15:30 ET, exits at 15:59 ET (29-min hold)
- [ ] Check: cost scales linearly with multipliers [1.0, 1.5, 2.0]
- [ ] Check: stop distance is reasonable for US30 (~5-500 points)
- [ ] Verify exit prices use 15:59 close (not 15:31 close — was a bug)

### Step 3: Run 19-step validation
- [ ] `cd backend && python validate_19steps.py --instrument US30 --data ../data/dukascopy/usa30idxusd-m1-bid-2021-01-01-2026-09-19.csv`
- [ ] Check: step 7 data validation passes (99.5% coverage, no duplicates)
- [ ] Check: step 8 backtest shows positive expectancy at 1.5x costs
- [ ] Check: step 9 trade audit passes (entries at 15:30, exits at 15:59)
- [ ] Check: step 10 holdout opened (not reopened)

### Step 4: Run full pipeline
- [ ] `cd backend && python pipeline.py`
- [ ] Check combined report in `backend/reports/c2_us30_combined.json`

### Step 5: Acquire NAS100 data
- [ ] Try Dukascopy instrument names (see `reports/nas100_acquisition_strategy.md`)
- [ ] If Dukascopy fails, try yfinance `^NDX` in 8-day chunks
- [ ] If all fail, document and note C2 validation is US30-only

### Step 6: Run NAS100 validation
- [ ] Same as steps 1-4 but for NAS100
- [ ] If NAS100 data unavailable, document as limitation

### Step 7: Final report
- [ ] Compile results from both instruments
- [ ] Write analysis report
- [ ] Update research status per docs/research-status.md

## Known Code Fixes Applied
1. Timestamp parsing: Added `unit='ms'` detection (CRITICAL)
2. Signal time: `entry_bar.index` → `entry_bar.name`
3. itertuples: `row.signal_time` → `row.Index`
4. Cost multiplier: `spread_points=1.0 * cost_mult`
5. Exit price: `iloc[0]` → `iloc[-1]` (15:59 close, not 15:31)
6. Performance: `to_session_tz` moved outside trade loop
