#!/usr/bin/env python3
"""Run strategy comparison on extended XAU/USD data from Hugging Face."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.services.hf_data_loader import load_hf_ohlc
from app.services.backtest_engine import BacktestConfig, run_walk_forward_windows
from app.models.instrument_profile import load_instrument_profiles


def main():
    df = load_hf_ohlc("XAUUSD", "15m")
    print(f"Data: {len(df)} bars, {df.index[0]} -> {df.index[-1]}")
    print(f"Duration: {df.index[-1] - df.index[0]}")
    print()

    profiles = load_instrument_profiles()

    configs = [
        ("Bot1_SMC", BacktestConfig(
            symbols=["XAUUSD"], strategy="smc", session_filter=True,
            regime_tag=True, lookback_days=30)),
        ("Bot1_SMC_reggate", BacktestConfig(
            symbols=["XAUUSD"], strategy="smc", session_filter=True,
            regime_tag=True, regime_gate=True, lookback_days=30)),
        ("Bot2_breakout_g2", BacktestConfig(
            symbols=["XAUUSD"], strategy="trend_breakout", session_filter=True,
            regime_tag=True, bot2_lookback=20, bot2_r_multiple=3.0, lookback_days=30)),
        ("Bot2_breakout_g4", BacktestConfig(
            symbols=["XAUUSD"], strategy="trend_breakout", session_filter=True,
            regime_tag=True, bot2_lookback=20, bot2_r_multiple=4.0,
            bot2_atr_stop_mult=2.5, lookback_days=30)),
    ]

    for name, cfg in configs:
        result = run_walk_forward_windows(
            {"XAUUSD": df}, cfg, "XAUUSD",
            n_windows=12, instrument_profiles=profiles)
        agg = result["aggregate"]
        print(f"\n{name}: trades={agg['total_trades']}  net=${agg['net_pnl_usd']:.2f}  "
              f"pf={agg['profit_factor']}  +win={agg['windows_positive']}  -win={agg['windows_negative']}")
        for w in result["windows"]:
            print(f"  W{w['window']:>2d}: net=${w['net_pnl_usd']:>9.2f}  "
                  f"wr={w['win_rate_percent']:>5.1f}%  trades={w['trades']:>3d}  "
                  f"pf={w['profit_factor']}  dd={w['maximum_drawdown_percent']:.2f}%")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
