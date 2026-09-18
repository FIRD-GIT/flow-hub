#!/usr/bin/env python3
"""Generate a markdown summary table from FLOW backtest JSON reports.

Reads all JSON files in research/backtests/ (or a specified subset),
extracts key metrics, and prints a markdown table to stdout.

Usage:
    python scripts/generate_backtest_summary.py
    python scripts/generate_backtest_summary.py --output research/backtest_summary.md
    python scripts/generate_backtest_summary.py --pattern "*7d*"
"""

import argparse
import csv
import json
import re
from pathlib import Path

REPORTS_DIR = Path("research/backtests")

FIELDS = [
    "symbol",
    "lookback_days",
    "risk_per_trade_percent",
    "signal_cooldown_minutes",
    "require_liquidity_sweep",
    "accepted_setups",
    "triggered_trades",
    "won_trades",
    "lost_trades",
    "expired_trades",
    "not_triggered_setups",
    "win_rate_percent",
    "gross_pnl_usd",
    "net_pnl_usd",
    "total_fees_usd",
    "maximum_drawdown_percent",
    "maximum_concurrent_risk_percent",
    "turnover_notional_usd",
]


def parse_filename(path: Path) -> dict:
    """Extract metadata from a backtest filename like:
    btcusd_7d_r0.50_c15_sweep_20260907T092557Z.json
    """
    stem = path.stem
    parts = stem.split("_")
    meta: dict = {"symbol": parts[0].upper() if parts else "", "lookback_days": 0, "risk_per_trade_percent": 0.0, "signal_cooldown_minutes": 0, "require_liquidity_sweep": False}
    for part in parts[1:]:
        if part.endswith("d") and part[:-1].isdigit():
            meta["lookback_days"] = int(part[:-1])
        elif part.startswith("r") and part[1:].replace(".", "").isdigit():
            meta["risk_per_trade_percent"] = float(part[1:])
        elif part.startswith("c") and part[1:].isdigit():
            meta["signal_cooldown_minutes"] = int(part[1:])
        elif part == "sweep":
            meta["require_liquidity_sweep"] = True
    return meta


def load_report(path: Path) -> dict:
    data = json.loads(path.read_text())
    summary = data.get("summary", {}) or {}
    sig_flow = data.get("signal_flow", {}) or {}
    meta = parse_filename(path)
    return {
        "symbol": meta["symbol"],
        "lookback_days": meta["lookback_days"],
        "risk_per_trade_percent": meta["risk_per_trade_percent"],
        "signal_cooldown_minutes": meta["signal_cooldown_minutes"],
        "require_liquidity_sweep": meta["require_liquidity_sweep"],
        "accepted_setups": sig_flow.get("accepted_setups", 0),
        "triggered_trades": sig_flow.get("triggered_trades", 0),
        "won_trades": summary.get("won_trades", 0),
        "lost_trades": summary.get("lost_trades", 0),
        "expired_trades": summary.get("expired_trades", 0),
        "not_triggered_setups": sig_flow.get("not_triggered_setups", 0),
        "win_rate_percent": summary.get("win_rate_percent", 0.0),
        "gross_pnl_usd": summary.get("gross_pnl_usd", 0.0),
        "net_pnl_usd": summary.get("net_pnl_usd", 0.0),
        "total_fees_usd": summary.get("total_fees_usd", 0.0),
        "maximum_drawdown_percent": summary.get("maximum_drawdown_percent", 0.0),
        "maximum_concurrent_risk_percent": sig_flow.get("maximum_concurrent_risk_percent", 0.0),
        "turnover_notional_usd": sig_flow.get("turnover_notional_usd", 0.0),
    }


def format_table(rows: list[dict]) -> str:
    headers = [
        "symbol", "lookback_days", "risk_%", "cooldown_min", "sweep",
        "accepted", "triggered", "won", "lost", "expired", "not_triggered",
        "win_rate_%", "gross_pnl", "net_pnl", "fees", "drawdown_%", "risk_%", "turnover_usd"
    ]
    lines = ["| " + " | ".join(h for h in headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        vals = []
        for h in headers:
            v = row.get(h, "")
            if isinstance(v, bool):
                v = "yes" if v else "no"
            elif isinstance(v, float):
                v = f"{v:.2f}"
            vals.append(str(v))
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a markdown summary from FLOW backtest reports")
    parser.add_argument("--pattern", default="*.json", help="Glob pattern for report files")
    parser.add_argument("--output", help="Write markdown to this file instead of stdout")
    parser.add_argument("--csv", help="Also write CSV to this path")
    args = parser.parse_args()

    files = sorted(REPORTS_DIR.glob(args.pattern))
    if not files:
        raise SystemExit(f"No files matched pattern '{args.pattern}' in {REPORTS_DIR}")

    rows = [load_report(f) for f in files]
    table = format_table(rows)

    if args.output:
        Path(args.output).write_text(table + "\n")
        print(f"Wrote summary to {args.output}")
    else:
        print(table)

    if args.csv:
        with open(args.csv, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        print(f"Wrote CSV to {args.csv}")


if __name__ == "__main__":
    main()