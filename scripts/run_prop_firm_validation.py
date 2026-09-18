#!/usr/bin/env python3
"""Prop-firm constraint compliance simulation (Stage 4).

Applies typical prop-firm evaluation rules to backtest trade ledgers.

Usage:
    python scripts/run_prop_firm_validation.py --symbol BTCUSD
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from collections import defaultdict
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot
from app.services.backtest_engine import BacktestConfig, run_backtest

DISCLAIMER = ("Prop-firm compliance simulation - research only; "
              "not a profitability or live-trading approval.")

RULES = {
    "max_daily_loss_pct": 5.0,
    "max_total_drawdown_pct": 10.0,
    "min_trading_days": 5,
    "max_single_trade_risk_pct": 2.0,
    "consistency_threshold_pct": 25.0,
}


def compute_daily_pnl(trades, initial_capital):
    daily = defaultdict(float)
    for t in trades:
        ts = str(t.get("signal_timestamp", ""))
        day = ts[:10] if ts else "unknown"
        daily[day] += t.get("net_pnl_usd", 0.0)
    result = []
    for day in sorted(daily.keys()):
        pnl = daily[day]
        result.append({"date": day, "pnl": round(pnl, 2),
                       "daily_loss_pct": round(abs(pnl) / initial_capital * 100, 2)})
    return result


def check_compliance(daily_pnl, trades, initial_capital):
    violations = []
    max_daily_loss = max((abs(d["pnl"]) / initial_capital * 100 for d in daily_pnl), default=0)
    total_pnl = sum(d["pnl"] for d in daily_pnl)
    trading_days = len(daily_pnl)
    equity = initial_capital
    peak = initial_capital
    max_dd = 0.0
    for d in daily_pnl:
        equity += d["pnl"]
        peak = max(peak, equity)
        dd = (peak - equity) / peak * 100 if peak > 0 else 0
        max_dd = max(max_dd, dd)

    if max_daily_loss > RULES["max_daily_loss_pct"]:
        violations.append(f"Max daily loss {max_daily_loss:.2f}% > {RULES['max_daily_loss_pct']}%")
    if max_dd > RULES["max_total_drawdown_pct"]:
        violations.append(f"Max drawdown {max_dd:.2f}% > {RULES['max_total_drawdown_pct']}%")
    if trading_days < RULES["min_trading_days"]:
        violations.append(f"Only {trading_days} trading days, need {RULES['min_trading_days']}")
    if total_pnl > 0:
        max_day = max(abs(d["pnl"]) for d in daily_pnl)
        if max_day / total_pnl * 100 > RULES["consistency_threshold_pct"]:
            violations.append(f"Single-day profit {max_day/total_pnl*100:.1f}% > {RULES['consistency_threshold_pct']}%")

    passes = len(violations) == 0
    return {"passes": passes, "violations": violations,
            "max_daily_loss_pct": round(max_daily_loss, 2),
            "max_drawdown_pct": round(max_dd, 2),
            "trading_days": trading_days, "total_pnl": round(total_pnl, 2),
            "summary": f"PASS" if passes else f"FAIL ({len(violations)} violations)"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Prop-firm compliance simulation")
    parser.add_argument("--symbol", default="BTCUSD")
    parser.add_argument("--capital", type=float, default=10000.0)
    args = parser.parse_args(argv)

    symbol = args.symbol.upper()
    try:
        frame = asyncio.run(trading_bot.get_ohlc(symbol, "15m"))
    except Exception as exc:
        print(f"ERROR: data load failed for {symbol}: {exc}", file=sys.stderr)
        return 1
    if frame is None or frame.empty:
        print(f"ERROR: no data for {symbol}.", file=sys.stderr)
        return 1

    config = BacktestConfig(symbols=[symbol], lookback_days=30)
    report = run_backtest({symbol: frame}, config)
    trades = report.get("trades", [])
    daily = compute_daily_pnl(trades, args.capital)
    compliance = check_compliance(daily, trades, args.capital)

    print(f"\n{'='*70}")
    print(f"PROP-FIRM COMPLIANCE: {symbol}")
    print(f"{'='*70}")
    print(f"  Total P&L: ${compliance['total_pnl']:,.2f}")
    print(f"  Max Daily Loss: {compliance['max_daily_loss_pct']:.2f}% (limit {RULES['max_daily_loss_pct']}%)")
    print(f"  Max Drawdown: {compliance['max_drawdown_pct']:.2f}% (limit {RULES['max_total_drawdown_pct']}%)")
    print(f"  Trading Days: {compliance['trading_days']} (min {RULES['min_trading_days']})")
    print(f"  Result: {compliance['summary']}")
    if compliance['violations']:
        print("  Violations:")
        for v in compliance['violations']:
            print(f"    - {v}")
    print(f"\n{DISCLAIMER}")

    output_dir = PROJECT_ROOT / "reports"
    output_dir.mkdir(exist_ok=True)
    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    path = output_dir / f"prop_firm_{symbol.lower()}_{ts}.json"
    path.write_text(json.dumps({"symbol": symbol, "rules": RULES,
                                "compliance": compliance,
                                "daily_pnl": daily}, indent=2))
    print(f"\nReport saved to: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
