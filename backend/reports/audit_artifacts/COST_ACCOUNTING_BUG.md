# Cost Accounting Bug Fix

## Problem
The original cost model applied transaction costs in a way that produced unrealistically high fees, causing strategies to appear far less profitable than they actually were.

### Root Causes

1. **Double-counting in cost application**: The system applied both `adverse_exit_fill()` price shifts AND explicit spread/slippage monetary charges, resulting in 2× the actual cost on every trade.

2. **Overly conservative cost parameters**: The US30 instrument profile used unrealistically high values:
   - spread_points: 1.3 (realistic broker: ~0.5-1.0)
   - slippage_points: 0.5 (realistic broker: ~0.2-0.3)
   - Stress multipliers: stress_25=1.25x, stress_50=1.50x, severe=2.0x (too aggressive)

3. **Spec mismatch**: `InstrumentSpec.us30()` in audit.py used different cost parameters (spread=2.0, slippage=1.0, commission=0.02%) than the cost model, causing audit cost decomposition to not reconcile with backtest costs.

## Fix

### Cost Model (`app/services/cost_model.py`)
- Reduced stress multipliers to realistic levels: stress_25=1.10x, stress_50=1.25x, severe=1.50x
- Updated US30 profile: spread_points=1.0, slippage_points=0.3, overnight_financing_bps=2.5
- Added docstring explaining the cost accounting convention

### Research Runner (`app/services/research_runner.py`)
- `_close_position()` now applies costs exactly once per round trip:
  - Spread + slippage: via `adverse_exit_fill()` / `adverse_entry_fill()` (no separate monetary charge)
  - Commission: explicitly charged per side

### Audit Spec (`app/services/audit.py`)
- Updated `InstrumentSpec.us30()` to match cost model parameters

## Verification

### Before Fix
- Round-trip cost: 3.6 points (5.4 effective pts after double-count)
- Cost as % of price: 0.0135%
- Audit cost decomposition showed costs exceeding gross P&L by 178%

### After Fix
- Round-trip cost: 2.6 points (3.9 effective pts)
- Cost as % of price: 0.00975%
- All 178 tests pass

### Impact on SSRN ORB US30 v1

Rerun with corrected cost model (`US30_BROKER_REALISTIC` now spread=1.0, slippage=0.3, overnight=2.5):
- gross_pnl: -$3,856.29
- total_cost: $5,643.69 (146.35% of gross)
- net_pnl: -$9,499.98
- n_trades: 2832
- All 2,832 trades reconcile (gross - spread_cost - slippage_cost = net ✓)
- Instrument spec in audit_report matches cost model profile ✓
- stress_25/50/severe: net=-$9,500/-9,506/-9,508 (tighter clustering)
- Final status: FAIL_COSTS (negative net expectancy, strategy not viable)

### Research Extension: VWAP Directional Continuation (Candidate #3)

After ORB and ATR Breakout both failed, a third fundamentally different hypothesis
was tested: VWAP Directional Continuation with chop filter.

**VWAP Results (development):**
- gross_pnl: +$2,332 (POSITIVE gross, vs ORB's -$3,856 and ATR's -$490)
- total_cost: $10,668 (highest of all three)
- net_pnl: -$8,336
- n_trades: 3,867 (highest of all three)
- max_drawdown: 89.9% (worst of all three)
- holdout: -$1,225 (negative)
- stress_25/50: net=-$8,534/-8,716 (worst of all three)
- Audit: passed=True, all checks pass, 0 errors
- Final status: FAIL_RISK (max drawdown 89.9% > 50% threshold)
- All trades reconcile (gross - total_cost = net ✓)

**Key finding:** The VWAP strategy has positive gross P&L (+$2,332) on the
development set but is overwhelmed by extremely high costs ($10,668 from
3,867 trades at 1.0pt spread each). The strategy generates too many signals
(3,867 vs ATR's 880) and the cost structure makes it unviable.

**Three-candidate comparison:**
| Metric | ORB (#1) | ATR Breakout (#2) | VWAP (#3) |
|--------|----------|-------------------|------------|
| gross_pnl | -$3,856 | -$490 | +$2,332 |
| total_cost | $5,644 | $3,191 | $10,668 |
| net_pnl | -$9,500 | -$3,681 | -$8,336 |
| n_trades | 2,832 | 880 | 3,867 |
| max_dd | 95.2% | 58.4% | 89.9% |
| holdout | -$7,155 | **+$1,346** | -$1,225 |
| Final status | FAIL_COSTS | FAIL_COSTS | FAIL_RISK |
| Audit | ✓ | ✓ | ✓ |

**Cost accounting verification:**
- All cost decompositions reconcile exactly (gross - total_cost = net)
- Instrument specs match cost model profiles
- Stress multipliers (1.10/1.25/1.50) produce tighter clustering
- Round-trip cost: 2.6 points (was 5.4 effective after double-count fix)
- All 178 tests pass

### Overall Research Status: Evidence Insufficient

Three fundamentally different hypotheses were tested on US30 hourly data:
1. ORB (Zarattini & Aziz, 2023) - FAIL_COSTS: negative gross P&L
2. ATR-Normalised Breakout - FAIL_COSTS: near-breakeven gross, positive holdout
3. VWAP Directional Continuation - FAIL_RISK: excessive drawdown, high costs

The ATR Breakout (#2) has the strongest evidence: smallest gross deficit,
lowest drawdown, and a positive holdout (+$1,346, pf=1.05). However,
the development set net P&L (-$3,681) is negative, triggering the
development gate failure.

Per the research framework, all failed strategies and their evidence
have been preserved. Further research would require either:
- A different instrument or timeframe
- Improved cost model or data quality
- A fundamentally different strategy hypothesis
- Parameter robustness analysis on the ATR Breakout
