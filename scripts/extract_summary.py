#!/usr/bin/env python3
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

with open(PROJECT_ROOT / "reports/bot_comparison.json") as f:
    r = json.load(f)
with open(PROJECT_ROOT / "reports/prop_forward_top.json") as f:
    p = json.load(f)

print("Comparison summary:", r["summary"])
print()
print("Top 5 viable:")
for c in r["ranked_viable"][:5]:
    print(f"  {c['label']:30s} {c['symbol']:6s} pf={c['pooled_pf']:6.2f} net=${c['net_pnl_usd']:8.2f} trades={c['total_trades']:3d}")
print()
print("Prop-firm + Forward:")
for res in p["results"]:
    pf = res["prop_firm"]
    fw = res["forward"]
    print(f"  {res['label']:30s} prop={'PASS' if pf['passes'] else 'FAIL':4s} pnl=${pf['total_pnl']:8.2f} fwd_pnl=${fw['forward_net_pnl']:8.2f} fwd_wr={fw['forward_wr']:5.1f}%")
