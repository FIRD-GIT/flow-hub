#!/usr/bin/env python3
"""FLOW multi-asset backtest CLI.

Configuration-driven backtests for XAUUSD, US30, and NDQ (Nasdaq Cash) with
dev/val/holdout splits and JSON reporting.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.cost_model import get_cost_model
from app.services.position_sizing import PositionSizer
from app.services.research_runner import run_strategy_backtest
from app.services.monte_carlo import run_bootstrap_mc, monte_carlo_to_dict
from app.services.research_strategies import (
    generate_atr_breakout_signal,
    generate_multi_speed_trend_signal,
    generate_regime_mean_rev_signal,
    generate_orb_signal,
    generate_vwap_continuation_signal,
    generate_htf_trend_signal,
    generate_vol_momentum_signal,
)

HISTORY_WINDOW = 1000

STRATEGY_MAP: Dict[str, Any] = {
    "atr_breakout": generate_atr_breakout_signal,
    "multi_speed_trend": generate_multi_speed_trend_signal,
    "regime_mean_rev": generate_regime_mean_rev_signal,
    "orb": generate_orb_signal,
    "vwap_continuation": generate_vwap_continuation_signal,
    "htf_trend": generate_htf_trend_signal,
    "vol_momentum": generate_vol_momentum_signal,
}

DATA_SOURCES: Dict[str, Dict[str, Any]] = {
    "XAUUSD": {
        "path": PROJECT_ROOT / "data" / "hf_cache" / "XAUUSD_1m.csv",
        "format": "dukascopy_m1",
        "native_tf": "1m",
    },
    "US30": {
        "path": PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv",
        "format": "dukascopy_1h",
        "native_tf": "1h",
    },
    "NDQ": {
        # Yahoo Finance ^NDX 1h history with provenance metadata in
        # data/research/NDQ_1h.meta.json (or legacy US100_1h.csv).
        "path": PROJECT_ROOT / "data" / "research" / "NDQ_1h.csv",
        "format": "research_1h",
        "native_tf": "1h",
    },
}

DEFAULT_CONFIG: Dict[str, Any] = {
    "history_window": HISTORY_WINDOW,
    "warmup_bars": 50,
    "time_exit_bars": 0,
    "same_candle_tp_sl_rule": "lost",
    "cost_efficiency_threshold": 0.5,
    "risk_per_trade_percent": 1.0,
    "atr_period": 14,
    "atr_stop_mult": 2.0,
    "r_multiple": 2.0,
    "lookback": 40,
    "breakout_atr_fraction": 0.5,
    "exit_mode": "fixed_r",
    "trend_filter": True,
    "trend_ema_period": 50,
    "trend_lookback": 20,
    "trend_momentum_period": 10,
    "trend_chop_threshold": 0.3,
    "signal_mode": "ema_cross",
    "htf_ema_period": 80,
    "stf_fast_ema": 20,
    "stf_slow_ema": 40,
    "mean_period": 20,
    "rsi_period": 14,
    "rsi_oversold": 30.0,
    "rsi_overbought": 70.0,
    "chop_threshold": 0.3,
    "mr_target_mult": 1.5,
    "vol_exclusion_pct": 90,
    "vol_lookback": 100,
    "session_start_utc": "08:00",
    "session_end_utc": "17:00",
    "vol_filter": "none",
    "vol_low_pct": 25,
    "vol_high_pct": 75,
    "orb_minutes": 30,
    "entry_mode": "close_above",
    "direction": "both",
    "vwap_session_start_utc": "08:00",
    "vwap_atr_fraction": 0.5,
    "chop_max_crosses": 5,
    "chop_lookback": 20,
    "session_open_hour": 13,
    "session_close_hour": 22,
    "mode": "gap_direction",
    "pullback_ema_period": 20,
    "pullback_buffer": 0.002,
    "mom_period": 10,
    "vol_pct_low": 20,
    "vol_pct_high": 80,
}


def parse_timeframe(timeframe: str) -> pd.Timedelta:
    """Convert a timeframe string such as 5m, 1h, or 1d to a Timedelta."""
    value = str(timeframe).strip().lower()
    if value.endswith("min"):
        return pd.Timedelta(minutes=int(value[:-3]))
    if value.endswith("m"):
        return pd.Timedelta(minutes=int(value[:-1]))
    if value.endswith("h"):
        return pd.Timedelta(hours=int(value[:-1]))
    if value.endswith("d"):
        return pd.Timedelta(days=int(value[:-1]))
    raise ValueError(
        f"Invalid timeframe {timeframe!r}; use forms like 1m, 5m, 15m, 1h, or 1d"
    )



def load_data(symbol: str, max_rows: Optional[int] = None) -> pd.DataFrame:
    """Load and normalize OHLCV data for one supported symbol."""
    if symbol not in DATA_SOURCES:
        raise ValueError(
            f"Unsupported symbol {symbol!r}; supported: {', '.join(DATA_SOURCES)}"
        )

    source = DATA_SOURCES[symbol]
    csv_path = Path(source["path"])
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Data file for {symbol} not found: {csv_path}. "
            "Add the Dukascopy CSV before backtesting this symbol."
        )

    print(f"Loading {symbol} from {csv_path} ...", flush=True)
    started = time.time()
    read_kwargs: Dict[str, Any] = {}
    if max_rows is not None:
        read_kwargs["nrows"] = max_rows

    if source["format"] == "dukascopy_m1":
        frame = pd.read_csv(
            csv_path, parse_dates=["datetime"], index_col="datetime", **read_kwargs
        )
        frame = frame.rename(
            columns={
                "<open>": "open",
                "<high>": "high",
                "<low>": "low",
                "<close>": "close",
                "<tickvol>": "volume",
            }
        )
    elif source["format"] == "dukascopy_1h" or source["format"] == "research_1h":
        frame = pd.read_csv(
            csv_path, parse_dates=["timestamp"], index_col="timestamp", **read_kwargs
        )
    else:
        raise ValueError(f"Unknown data format {source['format']!r}")

    required = ["open", "high", "low", "close"]
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise ValueError(f"{csv_path} is missing required columns: {missing}")
    if "volume" not in frame.columns:
        frame["volume"] = 0.0

    frame = frame[required + ["volume"]].apply(pd.to_numeric, errors="coerce")
    frame = frame.dropna().sort_index()
    frame = frame[~frame.index.duplicated(keep="first")]
    if frame.empty:
        raise ValueError(f"No usable rows found in {csv_path}")

    elapsed = time.time() - started
    print(
        f"Loaded {len(frame):,} native bars in {elapsed:.1f}s "
        f"({frame.index[0]} -> {frame.index[-1]})",
        flush=True,
    )
    return frame


def resample(frame: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Resample OHLCV data to a higher timeframe."""
    delta = parse_timeframe(timeframe)
    if delta <= pd.Timedelta(0):
        raise ValueError("Timeframe must be positive")
    if delta == pd.Timedelta(minutes=1):
        return frame
    aggregated = frame.resample(delta, label="left", closed="left").agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
    )
    return aggregated.dropna(subset=["open"]).sort_index()


def make_config(overrides: Optional[Dict[str, Any]] = None) -> SimpleNamespace:
    """Build a strategy configuration object with safe defaults."""
    values = dict(DEFAULT_CONFIG)
    values.update(overrides or {})
    return SimpleNamespace(**values)


def run_backtest_for_segment(
    frame: pd.DataFrame,
    strategy_name: str,
    symbol: str,
    config: SimpleNamespace,
    cost_model: Any,
    position_sizer: PositionSizer,
    initial_equity: float,
    segment_name: str,
) -> Dict[str, Any]:
    """Run one strategy on one chronological segment."""
    strategy_fn = STRATEGY_MAP[strategy_name]
    result = run_strategy_backtest(
        frame,
        strategy_fn,
        config,
        symbol=symbol,
        initial_equity=float(initial_equity),
        cost_model=cost_model,
        sizer=position_sizer,
        cost_efficiency_threshold=float(
            getattr(config, "cost_efficiency_threshold", 0.5)
        ),
        segment_name=segment_name,
    )
    result_dict = asdict(result)
    result_dict["segment"] = segment_name
    return result_dict


class _JsonEncoder(json.JSONEncoder):
    """Handle pandas/numpy values found in backtest trade records."""

    def default(self, obj: Any) -> Any:
        if isinstance(obj, pd.Timestamp):
            return obj.isoformat()
        if isinstance(obj, pd.Timedelta):
            return str(obj)
        if isinstance(obj, np.generic):
            return obj.item()
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="FLOW multi-asset backtest CLI for US30, US100, and XAUUSD",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="JSON strategy config file (required unless listing)",
    )
    parser.add_argument(
        "--symbol",
        choices=sorted(DATA_SOURCES),
        help="Override the config symbol",
    )
    parser.add_argument(
        "--strategy",
        choices=sorted(STRATEGY_MAP),
        help="Override the config strategy",
    )
    parser.add_argument(
        "--timeframe",
        help="Override the config timeframe (for example 5m, 15m, or 1h)",
    )
    parser.add_argument(
        "--cost-scenario",
        help="Override the cost scenario (base, stress_25, stress_50, severe)",
    )
    parser.add_argument(
        "--initial-equity",
        type=float,
        help="Override the initial account equity",
    )
    parser.add_argument(
        "--risk-pct",
        type=float,
        help="Override risk per trade as a percent of equity",
    )
    parser.add_argument(
        "--rows",
        type=int,
        help="Read at most this many native source rows (useful for smoke tests)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Use at most this many bars after resampling (useful for smoke tests)",
    )
    parser.add_argument(
        "--monte-carlo",
        action="store_true",
        default=False,
        help="Generate Monte Carlo simulation and equity curve PNG after backtest",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Override the JSON report output path",
    )
    parser.add_argument(
        "--list-strategies",
        action="store_true",
        help="Print supported strategies and exit",
    )
    parser.add_argument(
        "--list-symbols",
        action="store_true",
        help="Print supported symbols and exit",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_strategies or args.list_symbols:
        if args.list_strategies:
            print("\n".join(sorted(STRATEGY_MAP)))
        if args.list_symbols:
            print("\n".join(sorted(DATA_SOURCES)))
        return 0

    if args.config is None:
        parser.error(
            "--config is required unless using --list-strategies/--list-symbols"
        )
    if args.rows is not None and args.rows <= 0:
        parser.error("--rows must be positive")
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be positive")

    config_path = args.config.expanduser().resolve()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    user_config = json.loads(config_path.read_text())

    strategy_name = args.strategy or user_config.get("strategy")
    symbol = args.symbol or user_config.get("symbol", "XAUUSD")
    timeframe = args.timeframe or user_config.get("timeframe", "5m")
    cost_scenario = (
        args.cost_scenario
        or user_config.get("cost_model_scenario")
        or user_config.get("cost_scenario", "base")
    )
    initial_equity = (
        args.initial_equity
        if args.initial_equity is not None
        else user_config.get("initial_equity", 10_000.0)
    )

    if strategy_name not in STRATEGY_MAP:
        raise ValueError(
            f"Unknown strategy {strategy_name!r}; supported: "
            f"{', '.join(sorted(STRATEGY_MAP))}"
        )
    if symbol not in DATA_SOURCES:
        raise ValueError(
            f"Unsupported symbol {symbol!r}; supported: "
            f"{', '.join(sorted(DATA_SOURCES))}"
        )

    source = DATA_SOURCES[symbol]
    if not Path(source["path"]).exists():
        raise FileNotFoundError(
            f"Data file for {symbol} not found: {source['path']}. "
            "Add the Dukascopy CSV before backtesting this symbol."
        )
    source_delta = parse_timeframe(source["native_tf"])
    target_delta = parse_timeframe(timeframe)
    if target_delta < source_delta:
        raise ValueError(
            f"Cannot resample {symbol} native {source['native_tf']} data "
            f"down to {timeframe}"
        )

    strategy_params = user_config.get("params", {})
    config_overrides = dict(strategy_params)
    config_overrides["history_window"] = user_config.get(
        "history_window", HISTORY_WINDOW
    )
    config_overrides["warmup_bars"] = user_config.get("warmup_bars", 50)
    config_overrides["cost_efficiency_threshold"] = user_config.get(
        "cost_efficiency_threshold", 0.5
    )
    if "risk_per_trade_percent" in user_config:
        config_overrides["risk_per_trade_percent"] = user_config[
            "risk_per_trade_percent"
        ]
    if args.risk_pct is not None:
        config_overrides["risk_per_trade_percent"] = args.risk_pct
    config = make_config(config_overrides)

    cost_profile_name = user_config.get("cost_profile")
    if cost_profile_name is not None:
        from app.services.cost_model import DEFAULT_PROFILES

        profile = DEFAULT_PROFILES.get(str(cost_profile_name).upper())
        if profile is None:
            raise ValueError(
                f"Unknown cost profile {cost_profile_name!r}; supported: "
                f"{', '.join(sorted(DEFAULT_PROFILES))}"
            )
        cost_model = get_cost_model(symbol, scenario=cost_scenario, profile_override=profile)
    else:
        cost_model = get_cost_model(symbol, scenario=cost_scenario)

    frame = load_data(symbol, max_rows=args.rows)
    if target_delta != source_delta:
        frame = resample(frame, timeframe)
        print(
            f"Resampled to {timeframe}: {len(frame):,} bars "
            f"({frame.index[0]} -> {frame.index[-1]})",
            flush=True,
        )
    else:
        print(f"Using native {timeframe}: {len(frame):,} bars", flush=True)

    if args.limit is not None:
        frame = frame.tail(args.limit)
        print(f"Limited to latest {len(frame):,} bars by --limit", flush=True)
    if frame.empty:
        raise ValueError("No bars remained after resampling/limiting")



    splits = user_config.get("splits", {"dev": 0.6, "val": 0.2, "holdout": 0.2})
    total_bars = len(frame)
    dev_end = int(total_bars * float(splits["dev"]))
    val_end = dev_end + int(total_bars * float(splits["val"]))
    segments: Dict[str, pd.DataFrame] = {
        "dev": frame.iloc[:dev_end],
        "val": frame.iloc[dev_end:val_end],
        "holdout": frame.iloc[val_end:],
    }

    print(
        f"\nData split: dev={len(segments['dev']):,}, "
        f"val={len(segments['val']):,}, "
        f"holdout={len(segments['holdout']):,}",
        flush=True,
    )

    # `cost_model` was resolved above, honoring an optional `cost_profile`.
    position_sizer = PositionSizer(
        point_value=cost_model.profile.point_value,
        risk_per_trade_percent=float(
            getattr(config, "risk_per_trade_percent", 1.0)
        ),
    )

    minimum_bars = int(config.history_window) + 20
    results: Dict[str, Dict[str, Any]] = {}
    for segment_name, segment_frame in segments.items():
        if len(segment_frame) < minimum_bars:
            print(
                f"WARNING: {segment_name} has only {len(segment_frame):,} bars "
                f"and needs at least {minimum_bars:,}; marking insufficient.",
                flush=True,
            )
            results[segment_name] = {
                "segment": segment_name,
                "insufficient_data": True,
                "n_trades": 0,
                "net_pnl": 0.0,
                "win_rate": 0.0,
                "max_drawdown_pct": 0.0,
                "expectancy": 0.0,
                "profit_factor": None,
            }
            continue

        print(f"Running {strategy_name} on {segment_name} ...", flush=True)
        started = time.time()
        result_dict = run_backtest_for_segment(
            segment_frame.copy(),
            strategy_name,
            symbol,
            config,
            cost_model,
            position_sizer,
            float(initial_equity),
            segment_name,
        )
        results[segment_name] = result_dict
        print(
            f"  {segment_name}: {result_dict['n_trades']} trades "
            f"in {time.time() - started:.1f}s",
            flush=True,
        )

    report = {
        "meta": {
            "symbol": symbol,
            "strategy": strategy_name,
            "timeframe": timeframe,
            "cost_scenario": cost_scenario,
            "cost_profile": cost_profile_name or symbol,
            "initial_equity": float(initial_equity),
            "splits": splits,
            "native_timeframe": source["native_tf"],
            "source_path": str(source["path"]),
            "source_rows": int(args.rows) if args.rows is not None else None,
            "final_bars": int(total_bars),
            "strategy_params": dict(strategy_params),
            "config": dict(vars(config)),
            "created_at": datetime.now().isoformat(),
        },
        "results": results,
    }

    if args.output is not None:
        output_path = args.output.expanduser().resolve()
    else:
        stamp = int(time.time())
        output_path = (
            BACKEND_DIR
            / "reports"
            / f"backtest_{symbol}_{strategy_name}_{timeframe}_{stamp}.json"
        )

    if args.monte_carlo:
        try:
            import matplotlib.pyplot as plt
            holdout_result = results.get('holdout', {})
            holdout_trades = holdout_result.get('trades', [])
            if holdout_trades:
                mc_result = run_bootstrap_mc(
                    holdout_trades,
                    initial_equity=float(initial_equity),
                    n_simulations=2000,
                    seed=42,
                )
                mc_dict = monte_carlo_to_dict(mc_result)
                report['monte_carlo'] = mc_dict

                fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))

                equity_curve = [float(initial_equity)]
                for t in holdout_trades:
                    equity_curve.append(equity_curve[-1] + float(t.get('net_pnl_usd', 0.0)))
                trade_idx = list(range(len(equity_curve)))
                ax1.plot(trade_idx, equity_curve, color='steelblue', linewidth=2)
                ax1.axhline(y=float(initial_equity), color='gray', linestyle='--', alpha=0.7)
                ax1.fill_between(
                    trade_idx,
                    float(initial_equity),
                    equity_curve,
                    alpha=0.3,
                    color='steelblue',
                    label='Equity',
                )
                mc_median = mc_dict.get('median_terminal_equity')
                mc_p05 = mc_dict.get('p05_terminal_equity')
                mc_p95 = mc_dict.get('p95_terminal_equity')
                if mc_median is not None:
                    ax1.axhline(y=mc_median, color='green', linestyle='-', alpha=0.8, label=f'Median Terminal Equity: ${mc_median:,.0f}')
                if mc_p05 is not None:
                    ax1.axhline(y=mc_p05, color='red', linestyle='--', alpha=0.6, label=f'5th Percentile: ${mc_p05:,.0f}')
                if mc_p95 is not None:
                    ax1.axhline(y=mc_p95, color='red', linestyle='--', alpha=0.6, label=f'95th Percentile: ${mc_p95:,.0f}')
                ax1.set_title(f'Equity Curve (Holdout) - {symbol} {strategy_name} {timeframe}')
                ax1.set_xlabel('Trade #')
                ax1.set_ylabel('Equity ($)')
                ax1.legend(loc='upper left')
                ax1.grid(True, alpha=0.3)

                trade_pnls = [float(t.get('net_pnl_usd', 0.0)) for t in holdout_trades]
                if trade_pnls:
                    ax2.hist(trade_pnls, bins=30, color='skyblue', edgecolor='black', alpha=0.7)
                    ax2.axvline(x=0, color='black', linestyle='--', alpha=0.5)
                    exp_val = float(holdout_result.get('expectancy', 0.0))
                    ax2.axvline(x=exp_val, color='orange', linestyle='-', alpha=0.8, label=f'Expectancy: ${exp_val:,.2f}')
                    ax2.set_title('Per-Trade P&L Distribution (Holdout)')
                    ax2.set_xlabel('P&L ($)')
                    ax2.set_ylabel('Frequency')
                    ax2.legend(loc='upper right')
                    ax2.grid(True, alpha=0.3)

                plt.tight_layout()
                mc_stamp = int(time.time())
                mc_png_path = output_path.parent / f'equity_curve_{symbol}_{strategy_name}_{timeframe}_{mc_stamp}.png'
                fig.savefig(mc_png_path, dpi=150)
                plt.close(fig)
                report['meta']['monte_carlo_png'] = str(mc_png_path)
                print(f'✔ Monte Carlo plot saved to {mc_png_path}')
            else:
                print('⚠️  No trades in holdout; skipping Monte Carlo plot')
        except Exception as e:
            print(f'⚠️  Could not generate Monte Carlo plot: {e}')

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, cls=_JsonEncoder) + "\n")

    ho = results.get('holdout', {})
    ho_pnl = ho.get('net_pnl', 0.0)
    ho_trades = ho.get('n_trades', 0)
    ho_pf = ho.get('profit_factor') or 0.0
    ho_dd = ho.get('max_drawdown_pct', 0.0)

    if ho_trades >= 30 and ho_pnl > 0 and ho_pf > 1.0:
        status = "PASS"
    elif ho_trades >= 30 and ho_pnl > 0:
        status = "PASS (conditional)"
    elif ho_trades < 10:
        status = "FAIL (insufficient data)"
    else:
        status = "FAIL"

    report["status"] = status
    report["status_details"] = {
        "holdout_trades": ho_trades,
        "holdout_net_pnl": ho_pnl,
        "holdout_profit_factor": ho_pf,
        "holdout_max_drawdown_pct": ho_dd,
    }

    print("\n" + "=" * 70)
    print(f"  BACKTEST RESULT: {status}")
    print("=" * 70)
    print(f"  Holdout trades: {ho_trades}")
    print(f"  Holdout net P&L: ${ho_pnl:,.2f}")
    print(f"  Holdout profit factor: {ho_pf:.4f}")
    print(f"  Holdout max drawdown: {ho_dd:.1f}%")
    print(f"  Report saved to: {output_path}")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())

