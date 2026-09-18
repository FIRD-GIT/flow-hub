#!/usr/bin/env python3
"""R3 pre-registered H0 vs H1 in-sample hypothesis matrix (research only).

H1 (pre-registered in docs/smc_strategy_spec.md) tests whether requiring a
recent liquidity sweep BEFORE generating a signal improves or degrades the
strategy versus the unfiltered baseline (H0).

This is the ONLY zero-new-parameter R3 hypothesis: it uses the existing
`require_liquidity_sweep` flag on BacktestConfig. H2/H3/H4 require new
strategy parameter exposure (tp_pct/sl_pct/position_max_bars, inverted sweep
mapping) that does not exist in the engine and are therefore NOT run here.

Protocol (fixed, pre-registered):
  - Data: XAUUSD 15m via the app's public get_ohlc source (no paid/auth).
  - In-sample only: first 50% of bars by row count.
  - Costs locked identical to the Stage 4 baseline: fee 0.10%/side,
    slippage 0.05%/side, risk 0.50%/trade, cooldown 0, expiry 48h.
  - Two runs: require_liquidity_sweep False (H0) vs True (H1).

H0/H1 are evaluated ONLY for rejection, never for promotion beyond a
documented research hypothesis. Past performance does not predict future
performance; no profitability or live-trading approval is implied.

Usage (project root):
    python3 scripts/run_r3_h1.py [--symbol XAUUSD] [--out-dir reports]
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
from app.services.backtest_engine import BacktestConfig, run_backtest  # noqa: E402

DISCLAIMER = ("R3 research output - past performance does not predict future "
              "performance; not a profitability or live-trading approval.")

# Costs locked identical to Stage 4 baseline.
LOCKED = dict(fee_percent_per_side=0.10,
              slippage_percent_per_side=0.05,
              risk_per_trade_percent=0.50,
              signal_cooldown_minutes=0,
              signal_expiry_hours=48)  # 48h @ 15m (engine expires by hours)


def ledger_stats(report, span_minutes):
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
    return {
        "trades": len(closed),
        "net_pnl_usd": round(sum(t["net_pnl_usd"] for t in closed), 2),
        "gross_profit_usd": round(sum(win_pnls), 2),
        "gross_loss_usd": round(sum(loss_pnls), 2),
        "profit_factor": round(sum(win_pnls) / abs(sum(loss_pnls)), 3)
        if loss_pnls else None,
        "win_rate_percent": round(len(win_pnls) / len(resolved) * 100, 2)
        if resolved else 0.0,
        "avg_trade_pnl_usd": (round(sum(t["net_pnl_usd"] for t in closed)
                                    / len(closed), 2) if closed else 0.0),
        "max_consecutive_losses": worst,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="R3 H0 vs H1 in-sample matrix.")
    parser.add_argument("--symbol", default="XAUUSD")
    parser.add_argument("--out-dir", default="reports")
    args = parser.parse_args(argv)

    symbol = args.symbol.upper()
    print(f"Loading public 15m data for {symbol} ...")
    try:
        frame = asyncio.run(trading_bot.get_ohlc(symbol, "15m"))
    except Exception as exc:
        print(f"ERROR: data load failed for {symbol}: {exc}", file=sys.stderr)
        return 1
    if frame is None or frame.empty:
        print(f"ERROR: no data for {symbol}.", file=sys.stderr)
        return 1

    # In-sample ONLY: first 50% of bars by row count (pre-registered split).
    split = int(len(frame) * 0.5)
    insample = frame.iloc[:split].copy()
    tail = frame.iloc[split:].copy()
    print(f"Loaded {len(frame)} bars total; in-sample = first {split} bars "
          f"({insample.index[0]} .. {insample.index[-1]}). "
          f"Tail ({len(tail)} bars) is NOT used for H0/H1.")

    span_minutes = (insample.index[-1] - insample.index[0]).total_seconds() / 60

    def run(sweep):
        cfg = BacktestConfig(symbols=[symbol], require_liquidity_sweep=sweep,
                             **LOCKED)
        return run_backtest({symbol: insample}, cfg)

    results = {
        "H0": ledger_stats(run(False), span_minutes),
        "H1": ledger_stats(run(True), span_minutes),
    }

    print(f"\n{DISCLAIMER}\n")
    print(f"{'hyp':<5} {'trades':>7} {'net_pnl $':>12} {'win %':>7} "
          f"{'PF':>8} {'avg $':>10} {'max_loss_run':>14}")
    for hyp, st in results.items():
        print(f"{hyp:<5} {st['trades']:>7} {st['net_pnl_usd']:>12.2f} "
              f"{st['win_rate_percent']:>6.2f} "
              f"{str(st['profit_factor']):>8} {st['avg_trade_pnl_usd']:>10.2f} "
              f"{st['max_consecutive_losses']:>14}")

    # Pre-registered rejection criteria: any hypothesis with negative
    # cost-adjusted net P&L, profit factor < 1.0, or < 30 trades on a small
    # in-sample slice is REJECTED (not promoted).
    verdict = {}
    for hyp, st in results.items():
        rejects = []
        if st["net_pnl_usd"] <= 0:
            rejects.append("non-positive cost-adjusted net P&L")
        if st["profit_factor"] is None or st["profit_factor"] < 1.0:
            rejects.append("profit factor < 1.0")
        if st["trades"] < 30:
            rejects.append("< 30 trades (sample too small)")
        verdict[hyp] = {"rejected": bool(rejects), "reasons": rejects}

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"r3_h1_{symbol.lower()}_{stamp}.json"
    payload = {
        "stage": "R3-H1",
        "symbol": symbol,
        "timeframe": "15m",
        "split": "in_sample = first 50% bars; tail untouched",
        "costs_locked": LOCKED,
        "in_sample_bars": split,
        "in_sample_start": insample.index[0].isoformat(),
        "in_sample_end": insample.index[-1].isoformat(),
        "results": results,
        "rejection_verdict": verdict,
        "disclaimer": DISCLAIMER,
    }
    with open(out_path, "w") as fh:
        json.dump(payload, fh, indent=2, default=str)
    print(f"\nWrote {out_path}")
    print(json.dumps(verdict, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())