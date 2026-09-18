#!/usr/bin/env python3
"""Cycle 10 finalizer for the FLOW Edge Discovery Programme.

Reproduces the Final Gate + Cycle 10 logic from scripts/run_edge_discovery.py
exactly, but loads the already-written Cycle 6/7/8/9 JSON outputs from
reports/ instead of re-running the expensive engine cycles.

Usage:
    python3 scripts/finalize_edge_discovery.py
"""

import json
from datetime import datetime, timezone
from pathlib import Path

REPORT_DIR = Path(__file__).resolve().parent.parent / "reports"


def main() -> int:
    # --- Load cycle outputs (Cycles 6-9) ---
    with open(REPORT_DIR / "flow_edge_cycle_6_walkforward.json") as f:
        all_walkforward = json.load(f)
    with open(REPORT_DIR / "flow_edge_cycle_7_robustness.json") as f:
        all_stress = json.load(f)
    with open(REPORT_DIR / "flow_edge_cycle_8_prop_validation.json") as f:
        all_prop = json.load(f)
    with open(REPORT_DIR / "flow_edge_cycle_9_holdout.json") as f:
        all_holdout = json.load(f)

    # --- Final Gate (criteria identical to run_edge_discovery.py) ---
    # Schema-aware: the on-disk cycle 6 may come from either the current runner
    # ({"walk_forward": {pooled_pf, pct_positive_windows, pooled_net_pnl, ...}})
    # or an earlier version ({"summary": {pooled_pf_proxy, pct_positive, total_net, ...}}).
    def wf_fields(entry):
        wf_sum = entry.get("walk_forward")
        if wf_sum is None or (isinstance(wf_sum, dict) and "error" in wf_sum):
            wf_sum = entry.get("summary")
        if wf_sum is None or (isinstance(wf_sum, dict) and "error" in wf_sum):
            return None, 0, 0, 0, 0
        pooled_pf = wf_sum.get("pooled_pf")
        if pooled_pf is None:
            pooled_pf = wf_sum.get("pooled_pf_proxy")
        pct_pos = wf_sum.get("pct_positive_windows")
        if pct_pos is None:
            pct_pos = wf_sum.get("pct_positive")
        net_pnl = wf_sum.get("pooled_net_pnl")
        if net_pnl is None:
            net_pnl = wf_sum.get("total_net")
        return wf_sum, (pooled_pf or 0), (pct_pos or 0), (net_pnl or 0), (wf_sum.get("n_windows") or 0)

    print("--- Final Gate ---")
    candidates = {}
    for key, wf in all_walkforward.items():
        wf_sum, pooled_pf, pct_pos, net_pnl, n_win = wf_fields(wf)
        if wf_sum is None:
            continue
        stress = all_stress.get(key, {}).get("cost_stress", [])
        stressed_positive = all((r.get("net_pnl", 0) > 0) for r in stress if "error" not in r) if stress else False
        ho = all_holdout.get(key, {})
        holdout_positive = ho.get("net_pnl", 0) > 0 if "error" not in ho else False
        prop = all_prop.get(key, {})
        prop_compliant = prop.get("compliant", False) and prop.get("result_positive", False)
        passed = (pooled_pf >= 1.2 and pct_pos >= 50 and net_pnl > 0 and n_win >= 10
                  and stressed_positive and holdout_positive and prop_compliant)
        candidates[key] = {"wf_summary": wf_sum, "pooled_pf": pooled_pf, "pct_pos": pct_pos,
                           "net_pnl": net_pnl, "n_windows": n_win,
                           "cost_stress_passed": stressed_positive,
                           "holdout_positive": holdout_positive, "prop_firm_passed": prop_compliant,
                           "passed_final_gate": passed}
        print(f"  {key}: pooled_pf={pooled_pf:.3f} pct_pos={pct_pos:.1f}% net=${net_pnl:,.0f} "
              f"n_win={n_win} stress_ok={stressed_positive} holdout_ok={holdout_positive} "
              f"prop_ok={prop_compliant}")

    readiness = {}
    for key, c in candidates.items():
        if c["passed_final_gate"]:
            readiness[key] = "PAPER_FORWARD_CANDIDATE"
        elif c["pooled_pf"] > 1.0:
            readiness[key] = "RESEARCH_ONLY"
        else:
            readiness[key] = "REJECTED"

    # --- Cycle 10 markdown (same format as run_edge_discovery.py) ---
    with open(REPORT_DIR / "flow_edge_cycle_10_forward_readiness.md", "w") as f:
        f.write("# Cycle 10: Forward-Test Readiness\n\n## Final Gate Results\n\n")
        for key, status in readiness.items():
            f.write(f"- **{key}**: `{status}`\n")
        f.write("\n## Gate Criteria\n")
        f.write("- Pooled PF >= 1.2, positive-window pct >= 50%, net PnL > 0, windows >= 10\n")
        f.write("- Positive under +25% and +50% cost stress\n")
        f.write("- Positive untouched holdout\n")
        f.write("- Prop-firm compliant with positive PnL\n")

    # --- Machine-readable gate detail (addition; not in the runner) ---
    gate_out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "criteria": {
            "pooled_pf_min": 1.2,
            "pct_positive_windows_min": 50,
            "pooled_net_pnl_min": 0,
            "n_windows_min": 10,
            "cost_stress_positive_required": True,
            "holdout_positive_required": True,
            "prop_firm_compliant_and_positive_required": True,
        },
        "candidates": {},
    }
    for key, c in candidates.items():
        gate_out["candidates"][key] = {
            "pooled_pf": c["pooled_pf"],
            "pct_positive_windows": c["pct_pos"],
            "pooled_net_pnl": c["net_pnl"],
            "n_windows": c["n_windows"],
            "cost_stress_passed": c["cost_stress_passed"],
            "holdout_positive": c["holdout_positive"],
            "prop_firm_passed": c["prop_firm_passed"],
            "passed_final_gate": c["passed_final_gate"],
            "readiness": readiness[key],
        }

    with open(REPORT_DIR / "flow_edge_cycle_10_final_gate.json", "w") as f:
        json.dump(gate_out, f, indent=2)

    n_pass = sum(1 for s in readiness.values() if s == "PAPER_FORWARD_CANDIDATE")
    n_research = sum(1 for s in readiness.values() if s == "RESEARCH_ONLY")
    n_rej = sum(1 for s in readiness.values() if s == "REJECTED")
    print(f"\nGate results: {n_pass} PAPER_FORWARD_CANDIDATE / {n_research} RESEARCH_ONLY / {n_rej} REJECTED "
          f"(of {len(readiness)})")
    print("Wrote reports/flow_edge_cycle_10_forward_readiness.md")
    print("Wrote reports/flow_edge_cycle_10_final_gate.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
