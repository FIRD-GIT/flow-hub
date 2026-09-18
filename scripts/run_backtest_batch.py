#!/usr/bin/env python3
"""Batch runner for FLOW backtest experiments.

Reads a JSON config file describing multiple runs, calls
POST /api/trading/backtest for each configuration, and saves
the JSON responses under research/backtests/ with consistent
filenames.

Usage:
    python scripts/run_backtest_batch.py experiments/btc_7d_sweep.json
    python scripts/run_backtest_batch.py experiments/btc_7d_sweep.json --base-url http://localhost:8000

Config format (JSON):
{
  "runs": [
    {
      "symbol": "BTCUSD",
      "lookback_days": 7,
      "risk_per_trade_percent": 0.5,
      "signal_cooldown_minutes": 15,
      "require_liquidity_sweep": false
    }
  ]
}

All other backtest parameters use the defaults from run_backtest.py.
"""

import argparse
import datetime as dt
import json
from pathlib import Path
from urllib.request import Request, urlopen

DEFAULT_BASE_URL = "http://localhost:8000"
OUTPUT_DIR = Path("research/backtests")


def build_payload(run: dict) -> dict:
    symbol = run["symbol"].upper()
    lookback = int(run.get("lookback_days", 7))
    risk = float(run.get("risk_per_trade_percent", 0.5))
    cooldown = int(run.get("signal_cooldown_minutes", 15))
    require_sweep = bool(run.get("require_liquidity_sweep", False))

    return {
        "symbols": [symbol],
        "timeframe": "15m",
        "lookback_days": lookback,
        "initial_capital": 10000,
        "risk_per_trade_percent": risk,
        "max_total_risk_percent": 2.0,
        "signal_expiry_hours": 24,
        "signal_cooldown_minutes": cooldown,
        "fee_percent_per_side": 0.10,
        "slippage_percent_per_side": 0.05,
        "require_liquidity_sweep": require_sweep,
    }


def filename_for(run: dict, stamp: str) -> str:
    symbol = run["symbol"].lower()
    lookback = int(run.get("lookback_days", 7))
    risk = float(run.get("risk_per_trade_percent", 0.5))
    cooldown = int(run.get("signal_cooldown_minutes", 15))
    require_sweep = bool(run.get("require_liquidity_sweep", False))
    sweep_tag = "_sweep" if require_sweep else ""
    return f"{symbol}_{lookback}d_r{risk:.2f}_c{cooldown}{sweep_tag}_{stamp}.json"


def run_one(base_url: str, run: dict, stamp: str) -> Path:
    payload = build_payload(run)
    request = Request(
        f"{base_url.rstrip('/')}/api/trading/backtest",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=90) as response:
        result = json.load(response)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUTPUT_DIR / filename_for(run, stamp)
    out.write_text(json.dumps(result, indent=2, default=str) + "\n")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a batch of FLOW backtest experiments")
    parser.add_argument("config", help="Path to JSON config file")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    args = parser.parse_args()

    config = json.loads(Path(args.config).read_text())
    runs = config.get("runs", [])
    if not runs:
        raise SystemExit(f"No runs defined in {args.config}")

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    saved = []

    for run in runs:
        out = run_one(args.base_url, run, stamp)
        saved.append(out)
        print(f"Saved {out}")

    print(f"\nCompleted {len(saved)} runs, saved to {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()