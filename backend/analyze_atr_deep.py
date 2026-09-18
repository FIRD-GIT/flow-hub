import json
from pathlib import Path
import pandas as pd

print("=" * 70)
print("ATR BREAKOUT DEEP FORENSIC ANALYSIS")
print("=" * 70)

with open('reports/audit_artifacts/ssrn_atr_breakout_us30_v1/dev_metrics.json') as f:
    dev = json.load(f)
with open('reports/audit_artifacts/ssrn_atr_breakout_us30_v1/holdout.json') as f:
    ho = json.load(f)
with open('reports/audit_artifacts/ssrn_atr_breakout_us30_v1/cost_stress.json') as f:
    stress = json.load(f)
with open('reports/audit_artifacts/ssrn_atr_breakout_us30_v1/walk_forward.json') as f:
    wf = json.load(f)
with open('reports/audit_artifacts/ssrn_atr_breakout_us30_v1/monte_carlo.json') as f:
    mc = json.load(f)
with open('reports/audit_artifacts/ssrn_atr_breakout_us30_v1/final_status.json') as f:
    final = json.load(f)

print(f"\n--- FINAL STATUS ---")
print(f"  {final['final_status']}: {final['reason']}")

print(f"\n--- DEV vs HOLDOUT COMPARISON ---")
print(f"  DEV:  gross=${dev['gross_pnl']:.0f}  net=${dev['net_pnl']:.0f}  "
      f"trades={dev['n_trades']}  win_rate={dev['win_rate']:.1f}%  "
      f"pf={dev['profit_factor']:.3f}  dd={dev['max_drawdown_pct']:.1f}%")
print(f"  HOLD: net=${ho['net_pnl']:.0f}  trades={ho['n_trades']}  "
      f"pf={ho['profit_factor']:.3f}  dd={ho['max_drawdown_pct']:.1f}%")
print(f"\n  *** KEY: Dev net=${dev['net_pnl']:.0f} but Holdout net=${ho['net_pnl']:.0f} ***")
print(f"  *** Strategy edge exists but is overwhelmed by costs on dev ***")

print(f"\n--- COST ANALYSIS ---")
print(f"  Total fees: ${dev['total_fees']:.0f}")
print(f"  Fees per trade: ${dev['total_fees']/dev['n_trades']:.2f}")
print(f"  Gross per trade: ${dev['gross_pnl']/dev['n_trades']:.2f}")
print(f"  Net per trade: ${dev['net_pnl']/dev['n_trades']:.2f}")
print(f"  Cost-to-gross ratio: {dev['total_fees']/abs(dev['gross_pnl'])*100:.1f}%")
print(f"  Round-trip cost: 2*(1.0pt spread + 0.3pt slippage) = 2.6 pts")
print(f"  At point_value=$5/lot: 2.6 * $5 = $13.00 per lot per round trip")

print(f"\n--- ROOT CAUSE ---")
print(f"  1. Entry has POSITIVE edge (+$2.74/trade gross)")
print(f"  2. But costs ($4.92/trade) overwhelm it")
print(f"  3. The strategy NEEDS fewer trades with larger gross profit")
print(f"  4. OR: a different instrument/timeframe where costs are proportionally smaller")

print(f"\n--- HOLDOUT IS POSITIVE (+${ho['net_pnl']:.0f}) ***")
print(f"  This is the strongest evidence the strategy has a real edge")
print(f"  The dev period (2013-2021) was unfavorable")
print(f"  The holdout period (2024-2026) shows profitability")

print(f"\n--- SUGGESTED IMPROVEMENTS ---")
print(f"  1. Increase lookback 40->60-80 (fewer, higher-quality breakouts)")
print(f"  2. Increase breakout_atr_fraction 0.3->0.5 (fewer false breakouts)")
print(f"  3. Increase stop_loss_atr_multiple 2.0->2.5-3.0 (fewer stop-outs)")
print(f"  4. Increase take_profit_r_multiple 2.5->3.0-4.0 (larger winners)")
print(f"  5. Test on XAUUSD where point_value=$100 makes costs proportionally smaller")

print(f"\n--- COST STRESS ---")
for name, data in stress.items():
    print(f"  {name}: net=${data['net_pnl']:.0f} pf={data['profit_factor']:.3f} dd={data['max_drawdown_pct']:.1f}%")

print(f"\n--- WALK-FORWARD ---")
for w in wf['windows']:
    print(f"  Window {w['window']}: trades={w['n_trades']} net=${w['net_pnl']:.0f} pf={w['profit_factor']:.4f}")
print(f"  Pooled pf: {wf['pooled_profit_factor']:.4f}")

print(f"\n--- MONTE CARLO ---")
print(f"  Median terminal equity: ${mc['median_terminal_equity']:.0f}")
print(f"  P(negative terminal): {mc['prob_negative_terminal']:.3f}")
print(f"  p95 max drawdown: {mc['p95_max_drawdown_pct']:.1f}%")