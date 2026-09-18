#!/usr/bin/env python3
"""Generate Monte Carlo, P&L graphs and pass/fail for atr_breakout stress tests."""

import json
import glob
import os
from pathlib import Path

REPORTS_DIR = Path('/Users/firdab/Desktop/flow-hub/backend/reports')
OUT_DIR = Path('/Users/firdab/Desktop/flow-hub/backend/reports')
OUT_DIR.mkdir(exist_ok=True)

# Find all atr_breakout US30 1h reports
reports = {}
for f in REPORTS_DIR.glob('backtest_US30_atr_breakout_1h_*.json'):
    d = json.load(open(f))
    scenario = d['meta'].get('cost_scenario', 'unknown')
    reports[scenario] = d

print("=" * 70)
print("  ATR BREAKOUT - US30 (1h) STRESS TEST SUMMARY")
print("=" * 70)

scenario_order = ['base', 'stress_25', 'stress_50']
pass_fail = {}

for scenario in scenario_order:
    d = reports.get(scenario)
    if not d:
        print(f"\n--- {scenario.upper()}: NO DATA ---")
        pass_fail[scenario] = "NO DATA"
        continue

    print(f"\n--- {scenario.upper()} ---")
    holdout = d['results'].get('holdout', {})
    val = d['results'].get('val', {})
    dev = d['results'].get('dev', {})

    for name, seg in [('Dev', dev), ('Val', val), ('Holdout', holdout)]:
        n = seg.get('n_trades', 0)
        pnl = seg.get('net_pnl', 0)
        wr = seg.get('win_rate', 0)
        pf = seg.get('profit_factor')
        dd = seg.get('max_drawdown_pct', 0)
        pf_str = f"{pf:.4f}" if pf else "N/A"
        print(f"  {name:10}: {n:4} trades | WR {wr:5.1f}% | P&L ${pnl:9.2f} | PF {pf_str} | DD {dd:5.1f}%")

    # PASS/FAIL logic
    ho_pnl = holdout.get('net_pnl', 0) if holdout else 0
    ho_trades = holdout.get('n_trades', 0) if holdout else 0
    ho_pf = holdout.get('profit_factor', 0) if holdout else 0

    if ho_trades >= 30 and ho_pnl > 0 and ho_pf > 1.0:
        status = "PASS"
    elif ho_trades >= 30 and ho_pnl > 0:
        status = "PASS (conditional)"
    elif ho_trades < 10:
        status = "FAIL (insufficient data)"
    else:
        status = "FAIL"

    pass_fail[scenario] = status
    print(f"  >> STATUS: {status}")

print("\n" + "=" * 70)
for s in scenario_order:
    print(f"  {s.upper():15}: {pass_fail[s]}")
print("=" * 70)

# Save pass/fail summary
summary_path = OUT_DIR / 'atr_breakout_passfail.json'
with open(summary_path, 'w') as f:
    json.dump(pass_fail, f, indent=2)
print(f"\nPass/fail saved to {summary_path}")