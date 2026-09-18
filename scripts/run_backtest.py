#!/usr/bin/env python3
"""Save a local FLOW backtest response for research logging only."""

import argparse
import datetime as dt
import json
from pathlib import Path
from urllib.request import Request, urlopen


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--symbol", default="BTCUSD")
    parser.add_argument("--lookback-days", type=int, default=7)
    args = parser.parse_args()

    payload = {
        "symbols": [args.symbol.upper()],
        "timeframe": "15m",
        "lookback_days": args.lookback_days,
        "initial_capital": 10000,
        "risk_per_trade_percent": 0.5,
        "max_total_risk_percent": 2.0,
        "signal_expiry_hours": 24,
        "signal_cooldown_minutes": 15,
        "fee_percent_per_side": 0.10,
        "slippage_percent_per_side": 0.05,
    }
    request = Request(
        f"{args.base_url.rstrip('/')}/api/trading/backtest",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=90) as response:
        result = json.load(response)

    output_dir = Path("research/backtests")
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = output_dir / f"{args.symbol.lower()}_{args.lookback_days}d_{stamp}.json"
    output.write_text(json.dumps(result, indent=2, default=str) + "\n")
    print(f"Saved research backtest response to {output}")


if __name__ == "__main__":
    main()