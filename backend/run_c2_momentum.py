#!/usr/bin/env python3
"""C2 Rest-of-Day Momentum backtest runner.

Built from scratch for C2 strategy (NOT templated off run_intraday_backtest_fast.py
for strategy logic). Only cost-model and session-filter wiring patterns from
existing code are reused.

Spec: brief section 6, c2_rest_of_day_into_close
- US30, NAS100 primary. XAUUSD exploratory only (plumbing test).
- Entry 15:30 ET: z = (return since prev 16:00 close) / (60-session std).
  Long if z >= 0.5, short if z <= -0.5, else no trade.
- Exit 15:59 ET. Stop = 1.0 x 20-session median 30-min range.
- Risk 0.25% per trade. Cost multipliers [1.0, 1.5, 2.0].

Usage:
    cd backend && python run_c2_momentum.py --instrument XAUUSD --data ../data/hf_cache/XAUUSD_1m.csv --mode plumbing --limit 200000
"""
import sys
import json
import hashlib
import argparse
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd
import yaml

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.cost_model import CostModel, InstrumentCostProfile
from app.services.position_sizing import PositionSizer


# --- Data loading ---------------------------------------------------------

def load_data(path: str, instrument: str, limit: Optional[int] = None) -> pd.DataFrame:
    read_kw = {"nrows": limit} if limit else {}
    df = pd.read_csv(path, **read_kw)
    df.columns = [c.strip("<>").strip().lower() for c in df.columns]

    if "unnamed: 0" in df.columns:
        df = df.drop(columns=["unnamed: 0"])

    dt_col = "datetime" if "datetime" in df.columns else "timestamp"
    df[dt_col] = pd.to_datetime(df[dt_col])
    if df[dt_col].dt.tz is None:
        df[dt_col] = df[dt_col].dt.tz_localize("UTC")

    df = df.set_index(dt_col)
    df.index.name = "datetime"

    if "tickvol" in df.columns and "volume" not in df.columns:
        df = df.rename(columns={"tickvol": "volume"})

    keep = [c for c in ["open", "high", "low", "close", "volume"] if c in df.columns]
    return df[keep].sort_index()


# --- Timezone helpers ------------------------------------------------------

def to_session_tz(df: pd.DataFrame, tz: str = "America/New_York") -> pd.DataFrame:
    out = df.copy()
    out.index = out.index.tz_convert(tz)
    return out


def hour_min(dt: datetime) -> float:
    return dt.hour + dt.minute / 60.0


# --- C2 signal computation -------------------------------------------------

def compute_signals(df_1m: pd.DataFrame) -> pd.DataFrame:
    """Compute C2 z-score signals at 15:30 ET. For plumbing test on any instrument."""
    df = to_session_tz(df_1m)
    dates = df.index.normalize().unique()

    records = []
    prev_1600_close = None

    for i, date in enumerate(dates):
        day = df[df.index.normalize() == date]
        # Find bar at/after 15:30
        entry_mask = day.index.map(hour_min) >= 15.5
        entry_bars = day[entry_mask]
        if entry_bars.empty:
            prev_1600_close = None
            continue
        entry_bar = entry_bars.iloc[0]

        # Previous 16:00 close
        if prev_1600_close is None and i > 0:
            for j in range(i - 1, max(-1, i - 10), -1):
                prev_date = dates[j]
                prev_day = df[df.index.normalize() == prev_date]
                prev_mask = prev_day.index.map(hour_min) >= 16.0
                prev_bars = prev_day[prev_mask]
                if not prev_bars.empty:
                    prev_1600_close = prev_bars.iloc[0]["close"]
                    break

        if prev_1600_close is not None and prev_1600_close > 0:
            ret = (entry_bar["close"] - prev_1600_close) / prev_1600_close
            records.append({
                "signal_time": entry_bar.name,
                "date": date.date(),
                "entry_price": float(entry_bar["close"]),
                "prev_1600_close": float(prev_1600_close),
                "return": float(ret),
            })

        # Update prev 16:00 for next day
        p16_mask = day.index.map(hour_min) >= 16.0
        p16_bars = day[p16_mask]
        if not p16_bars.empty:
            prev_1600_close = p16_bars.iloc[0]["close"]

    if not records:
        cols = ["signal_time", "date", "entry_price", "prev_1600_close",
                "return", "rolling_std", "z_score", "signal"]
        return pd.DataFrame(columns=cols)

    result = pd.DataFrame(records).set_index("signal_time")
    result["rolling_std"] = result["return"].rolling(window=60, min_periods=30).std()
    result["z_score"] = result["return"] / result["rolling_std"]
    result["z_score"] = result["z_score"].replace([np.inf, -np.inf], np.nan)
    result["signal"] = "no_trade"
    result.loc[result["z_score"] >= 0.5, "signal"] = "long"
    result.loc[result["z_score"] <= -0.5, "signal"] = "short"
    return result


# --- Stop computation ------------------------------------------------------

def compute_stop_distance(df_1m: pd.DataFrame, stop_mult: float = 1.0,
                            stop_sessions: int = 20) -> float:
    """20-session median 30-minute range x stop_mult."""
    df = to_session_tz(df_1m)
    ranges = []
    for date in df.index.normalize().unique()[-50:]:
        day = df[df.index.normalize() == date]
        win = day[(day.index.map(hour_min) >= 15.5) & (day.index.map(hour_min) <= 16.0)]
        if len(win) >= 2:
            ranges.append(win["high"].max() - win["low"].min())
    ranges = ranges[-stop_sessions:]
    return float(np.median(ranges)) * stop_mult if ranges else 0.0


# --- Trade simulation ------------------------------------------------------

def simulate_trades(signals: pd.DataFrame, df_1m: pd.DataFrame,
                     config: dict, instrument: str, cost_mult: float) -> dict:
    """Simulate 29-minute hold with stop and costs."""
    stop_dist = compute_stop_distance(df_1m,
                                       config["c2_rest_of_day_into_close"]["stop_median_30m_range_mult"],
                                       config["c2_rest_of_day_into_close"]["stop_lookback_sessions"])

    if signals.empty or signals["signal"].dropna().empty:
        return {"n_trades": 0, "net_pnl_pct": 0.0, "gross_pnl_pct": 0.0,
                "cost_pct": 0.0, "win_rate": 0.0, "profit_factor": 0.0,
                "max_drawdown_pct": 0.0, "expectancy": 0.0, "trades": []}

    trades = []
    for row in signals.itertuples():
        if getattr(row, "signal", "no_trade") == "no_trade":
            continue
        entry_time = getattr(row, "Index", None)
        if entry_time is None:
            entry_time = getattr(row, "signal_time", None)
        if entry_time is None:
            continue
        exit_time = entry_time + timedelta(minutes=29)

        df = to_session_tz(df_1m)
        exit_bars = df[(df.index > entry_time) & (df.index <= exit_time)]
        if exit_bars.empty:
            continue
        exit_price = exit_bars.iloc[0]["close"]
        entry_price = row.entry_price

        direction = row.signal
        if direction == "long":
            gross = (exit_price - entry_price) / entry_price
            stop_level = entry_price - stop_dist
        else:
            gross = (entry_price - exit_price) / entry_price
            stop_level = entry_price + stop_dist

        stop_hit = (exit_price <= stop_level) if direction == "long" else (exit_price >= stop_level)
        if stop_hit:
            gross = (stop_level - entry_price) / entry_price

        cp = InstrumentCostProfile(
            symbol=instrument.upper(),
            spread_points=1.0 * cost_mult,
            commission_per_lot=0.0,
            commission_percent=0.02 * cost_mult if instrument.upper() in ["US30", "NDQ"] else 0.04 * cost_mult,
            slippage_points=0.3 * cost_mult,
            overnight_financing_bps=0.0,
            point_value=5.0,
            lot_size=1.0,
        )
        cm = CostModel(profile=cp, scenario="base")
        rt_cost = cm.round_trip_points_cost() / 100.0
        net = gross - rt_cost

        trades.append({
            "entry_time": str(entry_time),
            "exit_time": str(exit_time),
            "entry_price": entry_price,
            "exit_price": exit_price,
            "signal": direction,
            "gross_pnl_pct": gross,
            "cost_pct": rt_cost,
            "net_pnl_pct": net,
            "stop_hit": stop_hit,
        })

    if not trades:
        return {"n_trades": 0, "net_pnl_pct": 0.0, "gross_pnl_pct": 0.0,
                "cost_pct": 0.0, "win_rate": 0.0, "profit_factor": 0.0,
                "max_drawdown_pct": 0.0, "expectancy": 0.0, "trades": []}

    n = len(trades)
    wins = sum(1 for t in trades if t["net_pnl_pct"] > 0)
    losses = sum(1 for t in trades if t["net_pnl_pct"] < 0)
    win_rate = wins / n
    gross_wins = sum(t["net_pnl_pct"] for t in trades if t["net_pnl_pct"] > 0)
    gross_losses = abs(sum(t["net_pnl_pct"] for t in trades if t["net_pnl_pct"] < 0))
    pf = gross_wins / gross_losses if gross_losses > 0 else float("inf")

    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for t in trades:
        equity += t["net_pnl_pct"]
        peak = max(peak, equity)
        dd = (peak - equity) / peak * 100 if peak > 0 else 0
        max_dd = max(max_dd, dd)

    total = sum(t["net_pnl_pct"] for t in trades)
    return {
        "n_trades": n, "net_pnl_pct": round(float(total), 6),
        "gross_pnl_pct": round(float(sum(t["gross_pnl_pct"] for t in trades)), 6),
        "cost_pct": round(float(sum(t["cost_pct"] for t in trades)), 6),
        "win_rate": round(win_rate, 4), "profit_factor": round(pf, 4),
        "max_drawdown_pct": round(max_dd, 4), "expectancy": round(total / n, 6),
        "trades": trades,
    }


# --- Main ------------------------------------------------------------------

def run_c2(instrument: str, data_path: str, config: dict,
            mode: str = "plumbing", limit: Optional[int] = None) -> dict:
    df = load_data(data_path, instrument, limit=limit)
    signals = compute_signals(df)
    stop = compute_stop_distance(df,
                                   config["c2_rest_of_day_into_close"]["stop_median_30m_range_mult"],
                                   config["c2_rest_of_day_into_close"]["stop_lookback_sessions"])
    active = signals[signals["signal"] != "no_trade"] if len(signals) > 0 else pd.DataFrame()

    results = {
        "instrument": instrument.upper(),
        "mode": mode,
        "spec_version": config.get("spec_version", "0.1.0-draft"),
        "stop_distance": stop,
        "n_signals": len(active),
        "total_bars": len(signals),
        "cost_multipliers": {},
    }
    for mult in config["global"]["cost_multipliers_to_run"]:
        r = simulate_trades(signals, df, config, instrument, mult)
        r["cost_multiplier"] = mult
        results["cost_multipliers"][str(mult)] = r

    return results


def main():
    parser = argparse.ArgumentParser(description="C2 backtest runner")
    parser.add_argument("--instrument", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--mode", default="plumbing", choices=["plumbing", "backtest"])
    parser.add_argument("--config", default=str(Path(__file__).parent / "c2_config.yaml"))
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    with open(args.config) as f:
        config = yaml.safe_load(f)

    print(f"C2 runner: instrument={args.instrument}, mode={args.mode}")
    results = run_c2(args.instrument.upper(), args.data, config, args.mode, args.limit)
    output = json.dumps(results, indent=2, default=str)
    if args.output:
        Path(args.output).write_text(output)
        print(f"Saved: {args.output}")
    else:
        print(output)
    return results


if __name__ == "__main__":
    main()
