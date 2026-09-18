#!/usr/bin/env python3
"""Chronological hold-out report for one symbol (single fixed split).

Loads 15m OHLC via the existing get_ohlc service (the same public
Kraken/Yahoo endpoints already used by the scheduled trading scan task; no
paid or authenticated data), runs the engine's run_walk_forward hold-out
evaluation, and prints an in-sample vs out-of-sample comparison.

Chronological hold-out report - research only; not a profitability or
live-trading approval.

Usage (from the project root):
    python3 scripts/run_walk_forward.py --symbol BTCUSD --split-ratio 0.7
"""
import argparse
import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot  # noqa: E402
from app.services.backtest_engine import BacktestConfig, run_walk_forward  # noqa: E402

DISCLAIMER = ("Chronological hold-out report - research only; not a profitability "
              "or live-trading approval.")


def _segment_row(symbol: str, label: str, bars: int, summary: dict) -> tuple:
    executed = summary["executed_trades"]
    avg_trade_pnl = summary["net_pnl_usd"] / executed if executed else 0.0
    return (symbol, label, bars, executed,
            f"{summary['win_rate_percent']:.1f}%", f"{avg_trade_pnl:.2f}",
            f"{summary['maximum_drawdown_percent']:.2f}%")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Single-split chronological hold-out evaluation for one symbol.")
    parser.add_argument("--symbol", default="BTCUSD",
                        help="one of BTCUSD, ETHUSD, XAUUSD, EURUSD")
    parser.add_argument("--split-ratio", type=float, default=0.7,
                        help="in-sample fraction; strictly between 0 and 1")
    parser.add_argument("--lookback-days", type=int, default=30,
                        help="engine lookback floor (segments auto-extend to their span)")
    args = parser.parse_args(argv)

    symbol = args.symbol.upper()
    try:
        frame = asyncio.run(trading_bot.get_ohlc(symbol, "15m"))
    except Exception as exc:  # network or parse failure
        print(f"ERROR: failed to load 15m data for {symbol}: {exc}", file=sys.stderr)
        return 1
    if frame is None or frame.empty:
        print(f"ERROR: no 15m data available for {symbol}.", file=sys.stderr)
        return 1

    config = BacktestConfig(symbols=[symbol], lookback_days=args.lookback_days)
    try:
        result = run_walk_forward({symbol: frame}, config, symbol, args.split_ratio)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(DISCLAIMER)
    print("symbol | segment   | bars | trades | win rate | avg trade P&L | max drawdown")
    print(" | ".join(str(v) for v in _segment_row(
        symbol, "in_sample", result["train_bars"], result["in_sample"]["summary"])))
    print(" | ".join(str(v) for v in _segment_row(
        symbol, "out_sample", result["test_bars"], result["out_of_sample"]["summary"])))
    print(f"train window: {result['train_start']} .. {result['train_end']}")
    print(f"test  window: {result['test_start']} .. {result['test_end']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
