import json

print("\n" + "=" * 70)
print("ORB vs VWAP ROOT CAUSE ANALYSIS")
print("=" * 70)

with open('reports/audit_artifacts/ssrn_orb_us30_v1/dev_metrics.json') as f:
    orb = json.load(f)
with open('reports/audit_artifacts/ssrn_vwap_continuation_us30_v1/dev_metrics.json') as f:
    vwap = json.load(f)

print(f"\n--- ORB (#1) ---")
print(f"  n_trades={orb['n_trades']}  win_rate={orb['win_rate']:.2f}%")
print(f"  gross_per_trade=${orb['gross_pnl']/orb['n_trades']:.2f} (NEGATIVE!)")
print(f"  fees_per_trade=${orb['total_fees']/orb['n_trades']:.2f}")
print(f"  net_per_trade=${orb['net_pnl']/orb['n_trades']:.2f}")
print(f"  avg_holding_bars={orb['avg_holding_bars']:.1f}")
print(f"  *** ROOT CAUSE: Entry signal has NO edge on US30_1h ***")
print(f"  *** The 5-minute ORB concept does not translate to 1-hour bars ***")
print(f"  *** Each trade LOSSES $1.36 on average BEFORE costs ***")
print(f"  *** Even with zero costs, ORB would lose ${orb['gross_pnl']:.0f} ***")
print(f"  *** Timeframe mismatch: 5m ORB designed for QQQ, not 1h US30 ***")

print(f"\n--- VWAP (#3) ---")
print(f"  n_trades={vwap['n_trades']}  win_rate={vwap['win_rate']:.2f}%")
print(f"  gross_per_trade=${vwap['gross_pnl']/vwap['n_trades']:.2f} (barely positive)")
print(f"  fees_per_trade=${vwap['total_fees']/vwap['n_trades']:.2f}")
print(f"  net_per_trade=${vwap['net_pnl']/vwap['n_trades']:.2f}")
print(f"  avg_holding_bars={vwap['avg_holding_bars']:.1f}")
print(f"  *** ROOT CAUSE: Too many trades with too small gross profit ***")
print(f"  *** 3,867 trades at $0.60 gross each = $2,332 total gross ***")
print(f"  *** But costs are $10,668 (4.6x gross profit) ***")
print(f"  *** The chop filter is not strict enough ***")
print(f"  *** Need: fewer signals, stricter entry filter ***")

print(f"\n--- MULTI-SPEED TREND (#4) ---")
print(f"  n_trades=661  gross_per_trade=${414.87/661:.2f}")
print(f"  fees_per_trade=$13.82 (most expensive!)")
print(f"  *** ROOT CAUSE: Used wrong cost model (spread=2.0, comm=0.02%) ***")
print(f"  *** Commission alone was $2,265.62 ***")
print(f"  *** With corrected costs, analysis would differ ***")
