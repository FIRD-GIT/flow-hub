#!/usr/bin/env python3
"""Analyze the bot comparison results."""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def main():
    with open(PROJECT_ROOT / "reports/bot_comparison.json") as f:
        r = json.load(f)

    print("=== TOP 15 VIABLE (pooled PF > 0.9) ===")
    print(f"{'label':<32} {'sym':<6} {'pf':>6} {'min_pf':>7} {'net':>9} {'trades':>7} {'+w':>3} {'-w':>3}")
    for c in r["ranked_viable"][:15]:
        print(f"{c['label']:<32} {c['symbol']:<6} {c['pooled_pf']:>6.2f} "
              f"{str(c['min_window_pf']):>7} {c['net_pnl_usd']:>9.2f} "
              f"{c['total_trades']:>7} {c['windows_positive']:>3} {c['windows_negative']:>3}")

    # Per-window for top candidate
    if r["ranked_viable"]:
        top = r["ranked_viable"][0]
        print(f"\n=== PER-WINDOW: {top['label']} ({top['symbol']}) ===")
        for w in top["windows"]:
            print(f"  W{w['window']}: net=${w['net_pnl_usd']:>8.2f}  "
                  f"wr={w['win_rate_percent']:>5.1f}%  trades={w['trades']:>3}  "
                  f"pf={w['profit_factor']}  dd={w['maximum_drawdown_percent']:.2f}%")

    # Bot 1 vs Bot 2 summary
    print("\n=== BOT 1 vs BOT 2 SUMMARY ===")
    b1 = [c for c in r["ranked_viable"] if c["strategy"] == "smc"]
    b2 = [c for c in r["ranked_viable"] if c["strategy"] == "trend_breakout"]
    print(f"Bot 1 (SMC) viable: {len(b1)}")
    print(f"Bot 2 (breakout) viable: {len(b2)}")
    if b2:
        print(f"Bot 2 best: {b2[0]['label']} {b2[0]['symbol']} pf={b2[0]['pooled_pf']} net=${b2[0]['net_pnl_usd']}")

    # Instrument breakdown
    print("\n=== BY INSTRUMENT (best per instrument) ===")
    by_sym = {}
    for c in r["ranked_viable"]:
        by_sym.setdefault(c["symbol"], []).append(c)
    for sym in sorted(by_sym):
        best = by_sym[sym][0]
        print(f"  {sym:<8} best={best['label']:<30} pf={best['pooled_pf']} net=${best['net_pnl_usd']:.2f} trades={best['total_trades']}")

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
