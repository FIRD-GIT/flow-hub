#!/usr/bin/env python3
"""Multi-window walk-forward evaluation harness for FLOW Hub.

Splits each instrument's data into N chronological, non-overlapping windows,
runs independent backtests per window, and aggregates results with robustness
analysis (consistency, worst/best window identification).

Usage (from project root):
    python scripts/run_walk_forward_multi.py --symbol BTCUSD --n-windows 3
    python scripts/run_walk_forward_multi.py --symbol XAUUSD --n-windows 4
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot  # noqa: E402
from app.services.backtest_engine import BacktestConfig, run_walk_forward_windows  # noqa: E402

DISCLAIMER = ("Multi-window walk-forward evaluation - research only; "
              "not a profitability or live-trading approval.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Multi-window walk-forward evaluation for one symbol.")
    parser.add_argument("--symbol", default="BTCUSD",
                        help="one of BTCUSD, ETHUSD, XAUUSD, US30, EURUSD")
    parser.add_argument("--n-windows", type=int, default=3,
                        help="number of walk-forward windows (>=2)")
    parser.add_argument("--lookback-days", type=int, default=30,
                        help="engine lookback floor")
    args = parser.parse_args(argv)

    symbol = args.symbol.upper()
    try:
        frame = asyncio.run(trading_bot.get_ohlc(symbol, "15m"))
    except Exception as exc:
        print(f"ERROR: failed to load 15m data for {symbol}: {exc}", file=sys.stderr)
        return 1
    if frame is None or frame.empty:
        print(f"ERROR: no 15m data available for {symbol}.", file=sys.stderr)
        return 1

    config = BacktestConfig(symbols=[symbol], lookback_days=args.lookback_days)
    try:
        result = run_walk_forward_windows({symbol: frame}, config, symbol, args.n_windows)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(DISCLAIMER)
    print(f"\nSymbol: {symbol} | Windows: {args.n_windows}")
    print("=" * 80)
    print(f"{'Window':<8} {'Bars':<8} {'Trades':<8} {'Net P&L':<12} {'Win Rate':<10} {'Max DD':<10}")
    print("-" * 80)
    for w in result["windows"]:
        print(f"{w['window']:<8} {w['bars']:<8} {w['trades']:<8} {w['net_pnl_usd']:<12.2f} "
              f"{w['win_rate_percent']:<10.1f} {w['maximum_drawdown_percent']:<10.2f}%")

    agg = result["aggregate"]
    print("-" * 80)
    print(f"\nAggregate:")
    print(f"  Total trades: {agg['total_trades']}")
    print(f"  Net P&L: {agg['net_pnl_usd']:.2f} USD")
    print(f"  Pooled win rate: {agg['pooled_win_rate_percent']:.1f}%")
    print(f"  Profit factor: {agg['profit_factor']:.4f}" if agg['profit_factor'] else "  Profit factor: N/A")
    print(f"  Worst window: {agg['worst_window']}")
    print(f"  Max window drawdown: {agg['max_window_drawdown_percent']:.2f}%")
    print(f"  Mean window drawdown: {agg['mean_window_drawdown_percent']:.2f}%")
    print(f"  Windows negative: {agg['windows_negative']}/{agg['windows']}")
    print(f"\nConsistency ratio: {agg['windows_positive']}/{agg['windows']} windows profitable")
    print(f"\nTrain/Test split info: see individual window start/end dates above.")
    print(f"\n{result.get('disclaimer', DISCLAIMER)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
