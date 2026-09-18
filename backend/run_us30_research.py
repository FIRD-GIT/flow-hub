"""Run research strategies against real US30 data."""
import json
from pathlib import Path
import pandas as pd

from app.services.research_strategies import (
    generate_multi_speed_trend_signal,
    generate_atr_breakout_signal,
    generate_orb_signal,
    generate_vwap_continuation_signal,
    generate_overnight_decomposition_signal,
    generate_regime_mean_rev_signal,
)
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import split_chronological, data_quality_report
from app.services.monte_carlo import run_trade_order_mc, monte_carlo_to_dict
from app.services.cost_model import get_cost_model


PROJECT_ROOT = Path(__file__).resolve().parent.parent
US30_CSV = PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv"


def load_us30():
    df = pd.read_csv(US30_CSV, index_col=0, parse_dates=True)
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna()


class TrendConfig:
    htf_ema_period = 80
    stf_fast_ema = 20
    stf_slow_ema = 40
    atr_period = 14
    atr_stop_mult = 2.0
    r_multiple = 2.5
    signal_mode = "ema_cross"
    warmup_bars = 50
    time_exit_bars = 0


class BreakoutConfig:
    lookback = 40
    atr_period = 14
    atr_stop_mult = 2.0
    r_multiple = 2.5
    breakout_atr_fraction = 0.3
    warmup_bars = 50
    time_exit_bars = 0


if __name__ == "__main__":
    df = load_us30()
    print(f"US30 data: {len(df)} bars, {df.index[0]} -> {df.index[-1]}")

    # Data quality check
    q = data_quality_report(df)
    print(f"Data quality: {len(q['issues'])} issues: {q['issues']}")

    # Split
    split = split_chronological(df, min_bars_per_segment=100)
    print(f"Split: dev={len(split.development)}, val={len(split.validation)}, "
          f"holdout={len(split.holdout)}, sufficient={split.sufficient_for_validation}")

    strategies = [
        ("multi_speed_trend", generate_multi_speed_trend_signal, TrendConfig()),
        ("atr_breakout", generate_atr_breakout_signal, BreakoutConfig()),
    ]

    results = {}
    for name, fn, cfg in strategies:
        result = run_strategy_backtest(
            split.development, fn, cfg, "US30",
            cost_model=get_cost_model("US30", scenario="base"),
        )
        results[name] = result
        print(f"\n{name}:")
        print(f"  Trades: {result.n_trades} (W{result.n_won}/L{result.n_lost})")
        print(f"  Net PnL: ${result.net_pnl:.2f}")
        print(f"  Gross PnL: ${result.gross_pnl:.2f}")
        print(f"  Fees: ${result.total_fees:.2f}")
        print(f"  Max DD: {result.max_drawdown_pct:.2f}%")
        print(f"  Win Rate: {result.win_rate:.1f}%")
        if result.profit_factor is not None:
            print(f"  Profit Factor: {result.profit_factor:.3f}")
        print(f"  Rejected by cost: {result.rejected_by_cost}")

        # Monte Carlo on development trades
        if result.n_trades >= 5:
            mc = run_trade_order_mc(
                [{"net_pnl_usd": t["net_pnl_usd"]} for t in result.trades],
                initial_equity=10000.0, n_simulations=5000, seed=42,
            )
            mc_dict = monte_carlo_to_dict(mc)
            print(f"  MC median terminal: ${mc_dict['median_terminal_equity']:.2f}")
            print(f"  MC P95 max DD: {mc_dict['p95_max_drawdown_pct']:.2f}%")
            print(f"  MC prob negative: {mc_dict['prob_negative_terminal']:.3f}")

    # Save results
    out = PROJECT_ROOT / "reports" / "us30_research_smoke.json"
    out.parent.mkdir(exist_ok=True)
    summary = {}
    for name, r in results.items():
        summary[name] = {
            "trades": r.n_trades, "won": r.n_won, "lost": r.n_lost,
            "net_pnl": round(r.net_pnl, 2), "gross_pnl": round(r.gross_pnl, 2),
            "max_dd_pct": round(r.max_drawdown_pct, 2),
            "win_rate": round(r.win_rate, 1),
            "profit_factor": r.profit_factor,
            "rejected_by_cost": r.rejected_by_cost,
        }
    out.write_text(json.dumps(summary, indent=2))
    print(f"\nResults saved to {out}")
