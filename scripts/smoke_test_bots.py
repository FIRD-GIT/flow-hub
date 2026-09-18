#!/usr/bin/env python3
"""Smoke test for Bot 1 (SMC) and Bot 2 (trend breakout) + regime features."""
import sys
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

from app.services.backtest_engine import BacktestConfig, run_backtest

BASE = datetime(2026, 1, 1)


def make_trending_bars(n=120):
    bars = []
    price = 100.0
    for i in range(n):
        if 30 <= i < 55:
            price += 3.0  # strong uptrend -> breakout long
        elif 80 <= i < 105:
            price -= 3.0  # strong downtrend -> breakout short
        else:
            price += 0.05 * (1 if i % 2 == 0 else -1)  # mild chop
        bars.append({"open": price, "high": price + 1, "low": price - 1,
                     "close": price, "volume": 1})
    return pd.DataFrame(bars, index=[BASE + timedelta(minutes=15 * i) for i in range(n)])


def main():
    df = make_trending_bars()

    # --- Bot 1 (SMC) ---
    c1 = BacktestConfig(symbols=["BTCUSD"], strategy="smc", regime_tag=True,
                        lookback_days=1)
    r1 = run_backtest({"BTCUSD": df}, c1)
    print(f"Bot 1 (SMC):      trades={r1['summary']['executed_trades']}  "
          f"net={r1['summary']['net_pnl_usd']:.2f}  "
          f"regime_tag={r1['config']['regime_tag']}")

    # --- Bot 2 (trend breakout) ---
    c2 = BacktestConfig(symbols=["BTCUSD"], strategy="trend_breakout",
                        bot2_lookback=15, regime_tag=True, lookback_days=1)
    r2 = run_backtest({"BTCUSD": df}, c2)
    print(f"Bot 2 (breakout): trades={r2['summary']['executed_trades']}  "
          f"net={r2['summary']['net_pnl_usd']:.2f}  "
          f"strategy={r2['config']['strategy']}")
    if r2["trades"]:
        t = r2["trades"][0]
        print(f"  first trade regime_vol_pct={t.get('regime_vol_percentile')}  "
              f"trend_proxy={t.get('regime_trend_proxy')}")

    # --- Bot 2 with regime gate ON ---
    c3 = BacktestConfig(symbols=["BTCUSD"], strategy="trend_breakout",
                        bot2_lookback=15, regime_tag=True, regime_gate=True,
                        lookback_days=1)
    r3 = run_backtest({"BTCUSD": df}, c3)
    rej = r3["signal_flow"].get("signals_rejected_by_regime", 0)
    print(f"Bot 2 + reg-gate: trades={r3['summary']['executed_trades']}  "
          f"regime_rejected={rej}")

    print("\nSMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
