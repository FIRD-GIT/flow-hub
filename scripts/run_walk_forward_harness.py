#!/usr/bin/env python3
"""Stage 3 Walk-Forward Evaluation & Robustness Validation.

Runs multi-window walk-forward evaluation for all available instruments
and performs failure/success attribution analysis.

Usage:
    python3 scripts/run_walk_forward_harness.py [--symbol BTCUSD] [--n-windows 4]
"""
import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot
from app.services.backtest_engine import BacktestConfig, run_walk_forward_windows
from app.models.instrument_profile import load_instrument_profiles

DISCLAIMER = ("Stage 3 walk-forward evaluation - research only; "
              "not a profitability or live-trading approval.")

ALL_SYMBOLS = ["BTCUSD", "ETHUSD", "XAUUSD", "US30", "EURUSD"]


def load_data(symbol: str, timeframe: str = "1h") -> Any:
    try:
        return asyncio.run(trading_bot.get_ohlc(symbol, timeframe))
    except Exception as exc:
        print(f"ERROR: failed to load data for {symbol}: {exc}", file=sys.stderr)
        return None


def run_wf_eval(symbol: str, data: Any, n_windows: int) -> Dict[str, Any]:
    if data is None or data.empty:
        return {"error": f"No data for {symbol}"}
    config = BacktestConfig(symbols=[symbol], lookback_days=730, timeframe="1h")
    return run_walk_forward_windows({symbol: data}, config, symbol, n_windows=n_windows)


def analyze_robustness(result: Dict[str, Any]) -> Dict[str, Any]:
    if "error" in result or "windows" not in result:
        return {"error": "No valid results"}
    windows = result["windows"]
    n_w = len(windows)
    net_pnls = [w["net_pnl_usd"] for w in windows]
    win_rates = [w["win_rate_percent"] for w in windows]
    dd = [w["maximum_drawdown_percent"] for w in windows]
    positive = sum(1 for w in windows if w["net_pnl_usd"] > 0)
    wr_stab = max(win_rates) - min(win_rates) if win_rates else 0
    dd_stab = max(dd) - min(dd) if dd else 0
    positive_ratio = positive / n_w if n_w > 0 else 0
    consistent = positive_ratio >= 0.5 and wr_stab <= 30 and dd_stab <= 5
    return {
        "positive_windows": positive, "n_windows": n_w,
        "positive_ratio": positive_ratio,
        "win_rate_range": wr_stab, "drawdown_range": dd_stab,
        "pnl_range": max(net_pnls) - min(net_pnls) if net_pnls else 0,
        "consistency_score": round(positive_ratio * 100 * (1 - wr_stab / 100), 2),
        "is_consistent": consistent,
        "aggregate": result["aggregate"],
    }


def failure_success_attribution(result: Dict[str, Any]) -> Dict[str, Any]:
    if "error" in result or "windows" not in result:
        return {"error": "No valid results"}
    windows = result["windows"]
    agg = {"by_window": {}, "best_windows": [], "worst_windows": [], "by_outcome": {"won": 0, "lost": 0}}
    for w in windows:
        label = f"W{w['window']}"
        if w["win_rate_percent"] > 60:
            cat = "high_performance"
        elif w["win_rate_percent"] < 40:
            cat = "low_performance"
        else:
            cat = "neutral"
        agg["by_window"][label] = {"win_rate": w["win_rate_percent"], "pnl": w["net_pnl_usd"], "category": cat}
    sorted_w = sorted(windows, key=lambda x: x["net_pnl_usd"])
    agg["worst_windows"] = [{"window": w["window"], "pnl": w["net_pnl_usd"]} for w in sorted_w[:2]]
    agg["best_windows"] = [{"window": w["window"], "pnl": w["net_pnl_usd"]} for w in sorted_w[-2:][::-1]]
    return agg


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Stage 3 Walk-Forward Evaluation")
    parser.add_argument("--symbol", default=None, help="specific symbol (default: all)")
    parser.add_argument("--n-windows", type=int, default=4, help="number of walk-forward windows")
    parser.add_argument("--output", default="reports/stage3_walk_forward.json", help="output path")
    args = parser.parse_args(argv)

    symbols = [args.symbol] if args.symbol else ALL_SYMBOLS
    n_windows = args.n_windows
    profiles = load_instrument_profiles()

    data_cache: Dict[str, Any] = {}
    for symbol in symbols:
        print(f"Loading data for {symbol}...")
        df = load_data(symbol)
        if df is not None and not df.empty:
            data_cache[symbol] = df
            print(f"  Loaded {len(df)} bars")

    if not data_cache:
        print("ERROR: No data available.")
        return 1

    RESULTS = {
        "metadata": {
            "timestamp": datetime.utcnow().isoformat(),
            "n_windows": n_windows,
            "symbols_evaluated": list(data_cache.keys()),
            "disclaimer": DISCLAIMER,
        },
        "walk_forward_results": {},
        "robustness_analysis": {},
        "attribution": {},
        "instrument_profiles_used": {},
    }

    for symbol in data_cache:
        print(f"\nEvaluating {symbol} with {n_windows} windows...")
        result = run_wf_eval(symbol, data_cache[symbol], n_windows)
        RESULTS["walk_forward_results"][symbol] = result
        if "error" not in result:
            RESULTS["robustness_analysis"][symbol] = analyze_robustness(result)
            RESULTS["attribution"][symbol] = failure_success_attribution(result)
            r = RESULTS["robustness_analysis"][symbol]
            print(f"  Consistency: {r.get('consistency_score', 'N/A')} | "
                  f"Positive: {r.get('positive_windows', 'N/A')}/{n_windows} | "
                  f"Net PnL: {result['aggregate']['net_pnl_usd']:.2f}")
        if symbol in profiles:
            RESULTS["instrument_profiles_used"][symbol] = {
                "fee_percent_per_side": profiles[symbol].fee_percent_per_side,
                "slippage_percent_per_side": profiles[symbol].slippage_percent_per_side,
                "point_value": profiles[symbol].point_value,
            }

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(RESULTS, f, indent=2, default=str)
    print(f"\nResults written to {output_path}")
    print(f"Disclaimer: {DISCLAIMER}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

