#!/usr/bin/env python3
"""Stage 4 robustness validation on live public data (research only).

Runs, for one symbol, against the app's existing public data sources
(Kraken/Yahoo via get_ohlc - no paid or authenticated access):
  1. a whole-period baseline backtest,
  2. the multi-window chronological walk-forward evaluator,
  3. a small, pre-declared parameter-sensitivity set (risk, cooldown, sweep),
  4. a conservative cost/fill stress matrix (fees x slippage).

Writes a JSON report to reports/ and prints summary tables.
Past performance does not predict future performance. Not a profitability
or live-trading approval.

Usage (from the project root):
    python3 scripts/run_stage4_validation.py --symbol XAUUSD --windows 6
"""
import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot  # noqa: E402
from app.services.backtest_engine import (  # noqa: E402
    BacktestConfig,
    run_backtest,
    run_walk_forward_windows,
)

DISCLAIMER = ("Stage 4 research output - past performance does not predict future "
              "performance; not a profitability or live-trading approval.")


def run_once(frame, symbol, **overrides):
    config = BacktestConfig(symbols=[symbol], **overrides)
    return run_backtest({symbol: frame}, config)


def ledger_stats(report, span_minutes):
    """Honest ledger-level diagnostics; Sharpe/Sortino deliberately not
    computed (per-trade equity sampling would not support a defensible
    annualised ratio with this engine's reporting)."""
    # Closed trades carry realised P&L: won/lost plus end_of_data force-closes
    # (Stage 4.0). Win rate stays scoped to won/lost (tp/sl verdicts only).
    closed = sorted(
        (t for t in report["trades"]
         if t.get("outcome") in ("won", "lost", "end_of_data")),
        key=lambda t: t["entry_timestamp"])
    resolved = [t for t in closed if t.get("outcome") in ("won", "lost")]
    win_pnls = [t["net_pnl_usd"] for t in resolved if t["net_pnl_usd"] > 0]
    loss_pnls = [t["net_pnl_usd"] for t in resolved if t["net_pnl_usd"] < 0]
    streak = worst = 0
    for trade in closed:
        streak = streak + 1 if trade["net_pnl_usd"] < 0 else 0
        worst = max(worst, streak)
    holding = sum((t["exit_timestamp"] - t["entry_timestamp"]).total_seconds() / 60
                  for t in closed
                  if t.get("exit_timestamp") and t.get("entry_timestamp"))
    longs = [t for t in closed if t["direction"] == "long"]
    shorts = [t for t in closed if t["direction"] == "short"]
    top3 = sum(t["net_pnl_usd"] for t in
               sorted(closed, key=lambda t: t["net_pnl_usd"], reverse=True)[:3])
    return {
        "trades": len(closed),
        "end_of_data_closes": len(closed) - len(resolved),
        "net_pnl_usd": round(sum(t["net_pnl_usd"] for t in closed), 2),
        "gross_profit_usd": round(sum(win_pnls), 2),
        "gross_loss_usd": round(sum(loss_pnls), 2),
        "profit_factor": round(sum(win_pnls) / abs(sum(loss_pnls)), 3) if loss_pnls else None,
        "win_rate_percent": round(len(win_pnls) / len(resolved) * 100, 2) if resolved else 0.0,
        "avg_win_usd": round(sum(win_pnls) / len(win_pnls), 2) if win_pnls else 0.0,
        "avg_loss_usd": round(sum(loss_pnls) / len(loss_pnls), 2) if loss_pnls else 0.0,
        "avg_trade_pnl_usd": (round(sum(t["net_pnl_usd"] for t in closed) / len(closed), 2)
                              if closed else 0.0),
        "max_consecutive_losses": worst,
        "exposure_percent": round(holding / span_minutes * 100, 2) if span_minutes else 0.0,
        "long_trades": len(longs),
        "long_net_pnl_usd": round(sum(t["net_pnl_usd"] for t in longs), 2),
        "short_trades": len(shorts),
        "short_net_pnl_usd": round(sum(t["net_pnl_usd"] for t in shorts), 2),
        "net_pnl_ex_top3_winners": round(sum(t["net_pnl_usd"] for t in resolved) - top3, 2),
        "max_drawdown_percent": round(report["summary"]["maximum_drawdown_percent"], 2),
        "total_fees_usd": round(report["summary"]["total_fees_usd"], 2),
        "sharpe_sortino": "not computed - methodology not supported by per-trade ledger",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Stage 4 robustness validation.")
    parser.add_argument("--symbol", default="XAUUSD")
    parser.add_argument("--windows", type=int, default=6)
    parser.add_argument("--out-dir", default="reports")
    args = parser.parse_args(argv)

    symbol = args.symbol.upper()
    print(f"Loading public 15m data for {symbol} ...")
    try:
        frame = asyncio.run(trading_bot.get_ohlc(symbol, "15m"))
    except Exception as exc:
        print(f"ERROR: data load failed for {symbol}: {exc}", file=sys.stderr)
        return 1
    if frame is None or frame.empty or len(frame) < args.windows * 25:
        print(f"ERROR: insufficient data for {symbol} "
              f"({0 if frame is None else len(frame)} bars).", file=sys.stderr)
        return 1

    span_minutes = (frame.index[-1] - frame.index[0]).total_seconds() / 60
    print(f"Loaded {len(frame)} bars: {frame.index[0]} .. {frame.index[-1]}")

    print("Running baseline ...")
    baseline = ledger_stats(run_once(frame, symbol), span_minutes)
    print("Running multi-window walk-forward ...")
    windows_result = run_walk_forward_windows(
        {symbol: frame}, BacktestConfig(symbols=[symbol]), symbol, args.windows)
    print("Running parameter sensitivity ...")
    sensitivity = {}
    for label, overrides in (
        ("risk_0.25", {"risk_per_trade_percent": 0.25}),
        ("risk_0.50", {}),
        ("risk_1.00", {"risk_per_trade_percent": 1.0}),
        ("cooldown_60m", {"signal_cooldown_minutes": 60}),
        ("sweep_required", {"require_liquidity_sweep": True}),
    ):
        sensitivity[label] = ledger_stats(run_once(frame, symbol, **overrides),
                                          span_minutes)
    print("Running cost stress matrix ...")
    stress = {}
    for fee in (0.10, 0.20, 0.30):
        for slip in (0.05, 0.10, 0.20):
            stress[f"fee{fee}_slip{slip}"] = ledger_stats(
                run_once(frame, symbol, fee_percent_per_side=fee,
                         slippage_percent_per_side=slip), span_minutes)

    report = {
        "disclaimer": DISCLAIMER,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "symbol": symbol,
        "bars": len(frame),
        "data_start": str(frame.index[0]),
        "data_end": str(frame.index[-1]),
        "cost_model": "fee/slippage percent-per-side, always adverse (fixed_bps)",
        "baseline": baseline,
        "walk_forward_windows": windows_result,
        "sensitivity": sensitivity,
        "stress": stress,
    }
    out_dir = PROJECT_ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"stage4_{symbol.lower()}_{stamp}.json"
    out_path.write_text(json.dumps(report, indent=2, default=str) + "\n")

    print(DISCLAIMER)
    print(f"\nSaved report to {out_path}")
    print("\n=== baseline ===")
    for key, value in baseline.items():
        print(f"  {key}: {value}")
    print("\n=== walk-forward windows ===")
    print("win | bars | trades | net PnL | win% | avg/trade | PF | maxDD% | L/S")
    for w in windows_result["windows"]:
        pf = w["profit_factor"] if w["profit_factor"] is not None else "-"
        print(f"  {w['window']} | {w['bars']} | {w['trades']} | {w['net_pnl_usd']:.2f} "
              f"| {w['win_rate_percent']:.1f} | {w['avg_trade_pnl_usd']:.2f} "
              f"| {pf} | {w['maximum_drawdown_percent']:.2f} "
              f"| {w['long_trades']}/{w['short_trades']}")
    agg = windows_result["aggregate"]
    print(f"  AGG | {agg['total_bars']} | {agg['total_trades']} | {agg['net_pnl_usd']:.2f} "
          f"| {agg['pooled_win_rate_percent']:.1f} | {agg['avg_trade_pnl_usd']:.2f} "
          f"| {agg['profit_factor'] or '-'} | {agg['max_window_drawdown_percent']:.2f} "
          f"| neg={agg['windows_negative']} pos={agg['windows_positive']} "
          f"worst={agg['worst_window']}")
    print("\n=== sensitivity ===")
    for label, stats in sensitivity.items():
        print(f"  {label}: trades={stats['trades']} net={stats['net_pnl_usd']} "
              f"win%={stats['win_rate_percent']} PF={stats['profit_factor']} "
              f"maxDD%={stats['max_drawdown_percent']}")
    print("\n=== stress ===")
    for label, stats in stress.items():
        print(f"  {label}: trades={stats['trades']} net={stats['net_pnl_usd']} "
              f"win%={stats['win_rate_percent']} PF={stats['profit_factor']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())