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

def load_data(path: str, instrument: str, limit: Optional[int] = None,
              source_tz: str = "Europe/Athens") -> pd.DataFrame:
    """Load 1-minute OHLCV.

    source_tz:
        'Europe/Athens' — MT4/MT5 exports (EET/EEST wall-clock strings).
        'UTC'          — Dukascopy native exports (epoch-ms timestamps).
    """
    read_kw = {"nrows": limit} if limit else {}
    df = pd.read_csv(path, **read_kw)
    df.columns = [c.strip("<>").strip().lower() for c in df.columns]

    if "unnamed: 0" in df.columns:
        df = df.drop(columns=["unnamed: 0"])

    dt_col = "datetime" if "datetime" in df.columns else ("timestamp_utc" if "timestamp_utc" in df.columns else "timestamp")
    raw = df[dt_col]
    # Auto-detect UTC for timestamp_utc columns (NAS100 CSVs from acquire_nas100.py)
    if dt_col == "timestamp_utc":
        source_tz = "UTC"
    if pd.api.types.is_numeric_dtype(raw) and raw.max() > 1e11:
        # Epoch milliseconds (Dukascopy) — always UTC
        df[dt_col] = pd.to_datetime(raw, unit="ms", utc=True)
    else:
        df[dt_col] = pd.to_datetime(df[dt_col])
        if df[dt_col].dt.tz is None:
            df[dt_col] = df[dt_col].dt.tz_localize(
                source_tz, ambiguous="NaT", nonexistent="NaT"
            )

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


# --- Skip filter: US market holidays & early-close days (2021-2025) ----------

# Hard-coded list of session dates to skip (date objects).
# NYSE holidays (full-day closures) + early-close days (13:00 ET close).
# The spec says: "Skip US early-close days, US holidays, entries where spread > 3× its median."
# We implement the first two here; spread filter is handled in the data layer if needed.

_SKIP_DATES = {
    # 2021
    "2021-01-01", "2021-01-18", "2021-02-15", "2021-04-02", "2021-05-31",
    "2021-06-18", "2021-07-05", "2021-09-06", "2021-11-25", "2021-11-26", "2021-12-24",
    # 2022
    "2021-12-31", "2022-01-17", "2022-02-21", "2022-04-15", "2022-05-30",
    "2022-06-20", "2022-07-04", "2022-09-05", "2022-11-24", "2022-11-25", "2022-12-26",
    # 2023
    "2023-01-02", "2023-01-16", "2023-02-20", "2023-04-07", "2023-05-29",
    "2023-06-19", "2023-07-03", "2023-07-04", "2023-09-04", "2023-11-23", "2023-11-24", "2023-12-25",
    # 2024
    "2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27",
    "2024-06-19", "2024-07-03", "2024-07-04", "2024-09-02", "2024-11-28", "2024-11-29", "2024-12-24", "2024-12-25",
    # 2025
    "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
    "2025-06-19", "2025-07-03", "2025-07-04", "2025-09-01", "2025-11-27", "2025-11-28", "2025-12-24", "2025-12-25",
}


def is_skip_session(date) -> bool:
    """
    Return True if the given session date (pd.Timestamp, datetime, or date)
    is a US market holiday, early-close day, or weekend (Sat/Sun).
    """
    if isinstance(date, pd.Timestamp):
        d = date.date()
    elif hasattr(date, "date"):
        d = date.date()
    else:
        d = date
    # Weekend check (Saturday=5, Sunday=6)
    if d.weekday() >= 5:
        return True
    return d.isoformat() in _SKIP_DATES


# --- C2 signal computation -------------------------------------------------

def compute_signals(df_1m: pd.DataFrame) -> pd.DataFrame:
    """Compute C2 z-score signals at 15:30 ET. Vectorized, no per-session loop."""
    df = to_session_tz(df_1m)

    # One 15:30 bar per session — keep the real timestamps for later
    bars_1530 = df.between_time("15:30", "15:30")
    bars_1530 = bars_1530[~bars_1530.index.normalize().duplicated(keep="first")].copy()
    signal_times = bars_1530.index.copy()
    bars_1530.index = bars_1530.index.normalize()

    # Skip holiday / early-close sessions BEFORE signal generation
    skip_mask = bars_1530.index.map(is_skip_session)
    if skip_mask.any():
        bars_1530 = bars_1530[~skip_mask]
        signal_times = signal_times[~skip_mask]

    # One 16:00 close per session
    closes_1600 = df.between_time("16:00", "16:00")["close"]
    closes_1600 = closes_1600[~closes_1600.index.normalize().duplicated(keep="first")].copy()
    closes_1600.index = closes_1600.index.normalize()

    # Align on the UNION of sessions so shift(1) is meaningful across gaps
    all_sessions = bars_1530.index.union(closes_1600.index).sort_values()
    entry = bars_1530["close"].reindex(all_sessions)
    close16 = closes_1600.reindex(all_sessions)
    prev_close = close16.shift(1)

    session_returns = (entry / prev_close) - 1.0
    rolling_std = session_returns.rolling(window=60, min_periods=30).std()
    z = session_returns / rolling_std
    z = z.replace([np.inf, -np.inf], np.nan)

    # Restrict back to sessions that have a 15:30 entry bar
    keep = bars_1530.index
    result = pd.DataFrame(index=signal_times)
    result["date"] = [t.date() for t in signal_times]
    result["entry_price"] = entry.reindex(keep).values
    result["prev_1600_close"] = prev_close.reindex(keep).values
    result["return"] = session_returns.reindex(keep).values
    result["rolling_std"] = rolling_std.reindex(keep).values
    result["z_score"] = z.reindex(keep).values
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
    """Simulate 29-minute hold with rolling stop and costs. No look-ahead."""
    if signals.empty or signals["signal"].dropna().empty:
        return {"n_trades": 0, "net_pnl_pct": 0.0, "gross_pnl_pct": 0.0,
                "cost_pct": 0.0, "win_rate": 0.0, "profit_factor": 0.0,
                "max_drawdown_pct": 0.0, "expectancy": 0.0, "trades": []}

    cfg = config["c2_rest_of_day_into_close"]
    stop_lookback = cfg["stop_lookback_sessions"]
    stop_mult = cfg["stop_median_30m_range_mult"]

    df = to_session_tz(df_1m)

    # Precompute daily 15:30-15:59 range, then rolling 20-session median
    win = df.between_time("15:30", "15:59")
    daily_range = win.groupby(win.index.normalize()).agg(
        hi=("high", "max"), lo=("low", "min")
    )
    daily_range["range"] = daily_range["hi"] - daily_range["lo"]
    rolling_median = daily_range["range"].rolling(
        window=stop_lookback, min_periods=stop_lookback
    ).median()
    rolling_median.index = rolling_median.index.normalize()
    rolling_median = rolling_median.shift(1)  # use PRIOR sessions' median, no look-ahead

    trades = []
    for row in signals.itertuples():
        if getattr(row, "signal", "no_trade") == "no_trade":
            continue
        entry_time = getattr(row, "Index", None)
        if entry_time is None:
            entry_time = getattr(row, "signal_time", None)
        if entry_time is None:
            continue
        entry_date = entry_time.normalize()

        # Look up rolling median stop distance for this trade's date
        stop_dist = rolling_median.get(entry_date, np.nan) * stop_mult
        if pd.isna(stop_dist) or stop_dist <= 0:
            continue  # not enough lookback yet or zero-range day (skip per spec)

        exit_time = entry_time + timedelta(minutes=29)
        exit_bars = df[(df.index > entry_time) & (df.index <= exit_time)]
        if exit_bars.empty:
            continue
        exit_price = exit_bars.iloc[-1]["close"]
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
        rt_cost_points = cm.round_trip_points_cost()
        rt_cost = rt_cost_points / entry_price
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
            "stop_dist": round(float(stop_dist), 2),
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
    active = signals[signals["signal"] != "no_trade"] if len(signals) > 0 else pd.DataFrame()

    results = {
        "instrument": instrument.upper(),
        "mode": mode,
        "spec_version": config.get("spec_version", "0.1.0-draft"),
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
