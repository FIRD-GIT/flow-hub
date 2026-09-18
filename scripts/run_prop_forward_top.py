#!/usr/bin/env python3
"""Prop-firm simulation + forward split for top candidates from comparison."""
import argparse
import asyncio
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot
from app.services.backtest_engine import BacktestConfig, run_backtest, run_walk_forward_windows
from app.models.instrument_profile import load_instrument_profiles

DISCLAIMER = "Prop-firm + forward test — research only."

RULES = {
    "max_daily_loss_pct": 5.0,
    "max_total_drawdown_pct": 10.0,
    "min_trading_days": 5,
    "max_single_trade_risk_pct": 2.0,
    "consistency_threshold_pct": 25.0,
}

FORWARD_SPLIT_RATIO = 0.20

INSTRUMENT_TIMEFRAMES = {
    "BTCUSD": "4h", "ETHUSD": "4h",
    "XAUUSD": "15m", "US30": "15m", "EURUSD": "15m",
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
            violations.append(f"Single-day {max_day/total_pnl*100:.1f}% > {RULES['consistency_threshold_pct']}%")
    passes = len(violations) == 0
    return {"passes": passes, "violations": violations,
            "max_daily_loss_pct": round(max_daily_loss, 2),
            "max_drawdown_pct": round(max_dd, 2),
            "trading_days": trading_days, "total_pnl": round(total_pnl, 2)}


def run_forward_test(symbol, data, config):
    """Train/holdout split: train on first 80%, forward on last 20%."""
    n = len(data)
    split_idx = int(n * (1 - FORWARD_SPLIT_RATIO))
    train = data.iloc[:split_idx]
    holdout = data.iloc[split_idx:]
    profiles = load_instrument_profiles()
    train_report = run_backtest({symbol: train}, config, instrument_profiles=profiles)
    forward_report = run_backtest({symbol: holdout}, config, instrument_profiles=profiles)
    ft = forward_report["trades"]
    w = sum(1 for t in ft if t.get("outcome") == "won")
    lo = sum(1 for t in ft if t.get("outcome") == "lost")
    res = w + lo
    wr = (w / res * 100) if res > 0 else 0.0
    npnl = sum(t.get("net_pnl_usd", 0.0) for t in ft)
    return {
        "train_bars": len(train), "forward_bars": len(holdout),
        "train_net_pnl": round(train_report["summary"]["net_pnl_usd"], 2),
        "train_trades": len(train_report["trades"]),
        "train_wr": round(train_report["summary"]["win_rate_percent"], 2),
        "forward_net_pnl": round(npnl, 2),
        "forward_trades": len(ft),
        "forward_resolved": res,
        "forward_won": w, "forward_lost": lo,
        "forward_wr": round(wr, 2),
    }


def load_data(symbol, timeframe):
    try:
        return asyncio.run(trading_bot.get_ohlc(symbol, timeframe))
    except Exception:
        return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-n", type=int, default=5)
    parser.add_argument("--output", default="reports/prop_forward_top.json")
    args = parser.parse_args(argv)

    with open(PROJECT_ROOT / "reports/bot_comparison.json") as f:
        comp = json.load(f)

    top = comp["ranked_viable"][: args.top_n]
    profiles = load_instrument_profiles()
    results = []

    for c in top:
        symbol = c["symbol"]
        tf = INSTRUMENT_TIMEFRAMES.get(symbol, "15m")
        print(f"\n=== {c['label']} ({symbol}) ===")
        data = load_data(symbol, tf)
        if data is None or data.empty:
            print("  NO DATA")
            continue

        snap = c["config_snapshot"]
        cfg_kwargs = {
            "symbols": [symbol], "lookback_days": 30,
            "session_filter": snap.get("session_filter", True),
            "regime_tag": snap.get("regime_tag", True),
            "regime_gate": snap.get("regime_gate", False),
            "strategy": snap.get("strategy", "smc"),
        }
        if snap.get("bot2_lookback") is not None:
            cfg_kwargs["bot2_lookback"] = snap["bot2_lookback"]
            cfg_kwargs["bot2_r_multiple"] = snap.get("bot2_r_multiple", 3.0)
            cfg_kwargs["bot2_atr_stop_mult"] = snap.get("bot2_atr_stop_mult", 2.0)
        config = BacktestConfig(**cfg_kwargs)

        # Prop-firm on full-data ledger.
        full_report = run_backtest({symbol: data}, config, instrument_profiles=profiles)
        all_trades = full_report.get("trades", [])
        daily = compute_daily_pnl(all_trades, config.initial_capital)
        compliance = check_compliance(daily, all_trades, config.initial_capital)
        print(f"  Prop-firm: {'PASS' if compliance['passes'] else 'FAIL'}  "
              f"pnl=${compliance['total_pnl']}  dd={compliance['max_drawdown_pct']}%  "
              f"days={compliance['trading_days']}")

        # Forward test.
        fwd = run_forward_test(symbol, data, config)
        print(f"  Forward: net=${fwd['forward_net_pnl']}  wr={fwd['forward_wr']}%  "
              f"trades={fwd['forward_resolved']}  (train net=${fwd['train_net_pnl']})")

        results.append({
            "label": c["label"],
            "symbol": symbol,
            "strategy": c["strategy"],
            "pooled_pf": c["pooled_pf"],
            "net_pnl_usd": c["net_pnl_usd"],
            "total_trades": c["total_trades"],
            "windows_positive": c["windows_positive"],
            "windows_negative": c["windows_negative"],
            "prop_firm": compliance,
            "forward": fwd,
        })

    report = {
        "metadata": {
            "generated_at": datetime.utcnow().isoformat(),
            "disclaimer": DISCLAIMER,
            "rules": RULES,
            "forward_split_ratio": FORWARD_SPLIT_RATIO,
            "top_n": args.top_n,
        },
        "results": results,
    }
    out = PROJECT_ROOT / args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str))
    print(f"\nSaved to: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
