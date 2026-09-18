#!/usr/bin/env python3
"""Deep analysis: per-window consistency and forward survival."""
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def main():
    with open(PROJECT_ROOT / "reports/bot_comparison.json") as f:
        comp = json.load(f)

    print("=== PER-WINDOW DETAIL: Top 8 candidates ===")
    for c in comp["ranked_viable"][:8]:
        print(f"\n{c['label']} ({c['symbol']}) pf={c['pooled_pf']} net=${c['net_pnl_usd']:.2f}")
        for w in c["windows"]:
            print(f"  W{w['window']}: net=${w['net_pnl_usd']:>8.2f}  "
                  f"wr={w['win_rate_percent']:>5.1f}%  trades={w['trades']:>3}  "
                  f"pf={w['profit_factor']}  dd={w['maximum_drawdown_percent']:.2f}%")

    # Check: how many candidates have ALL windows profitable?
    print("\n=== CONSISTENCY CHECK ===")
    all_pos = [c for c in comp["ranked_viable"] if c["windows_negative"] == 0]
    three_of_four = [c for c in comp["ranked_viable"] if c["windows_positive"] >= 3]
    print(f"All windows profitable: {len(all_pos)}")
    print(f"3+ of 4 windows profitable: {len(three_of_four)}")
    for c in three_of_four:
        print(f"  {c['label']:<32} {c['symbol']:<6} net=${c['net_pnl_usd']:.2f} "
              f"pf={c['pooled_pf']} trades={c['total_trades']}")

    # Regime gate effect
    print("\n=== REGIME GATE EFFECT ===")
    base = [c for c in comp["all_results"] if "reggate" not in c["label"]]
    reggate = [c for c in comp["all_results"] if "reggate" in c["label"]]
    base_pos = sum(1 for c in base if c and c.get("net_pnl_usd", 0) > 0)
    reg_pos = sum(1 for c in reggate if c and c.get("net_pnl_usd", 0) > 0)
    print(f"Base configs with positive net: {base_pos}/{len(base)}")
    print(f"Reggate configs with positive net: {reg_pos}/{len(reggate)}")

    # Bot 1 vs Bot 2 positive rate
    b1_pos = [c for c in comp["all_results"] if c["strategy"] == "smc" and c.get("net_pnl_usd", 0) > 0]
    b2_pos = [c for c in comp["all_results"] if c["strategy"] == "trend_breakout" and c.get("net_pnl_usd", 0) > 0]
    b1_all = [c for c in comp["all_results"] if c["strategy"] == "smc"]
    b2_all = [c for c in comp["all_results"] if c["strategy"] == "trend_breakout"]
    print(f"\nBot 1 (SMC) positive: {len(b1_pos)}/{len(b1_all)}")
    print(f"Bot 2 (breakout) positive: {len(b2_pos)}/{len(b2_all)}")

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
