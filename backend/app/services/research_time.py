"""Timeframe parsing and OHLCV resampling helpers for FLOW research."""
from __future__ import annotations

import pandas as pd


def parse_timeframe(timeframe: str) -> pd.Timedelta:
    """Parse timeframe strings such as 1m, 5m, 15m, 1h, 4h, and 1d."""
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
        f"Invalid timeframe {timeframe!r}; use forms like 1m, 5m, 15m, 1h, 4h, or 1d"
    )


def resample_ohlcv(frame: pd.DataFrame, timeframe: str | pd.Timedelta) -> pd.DataFrame:
    """Resample OHLCV rows upward only. Directional integrity is preserved."""
    delta = parse_timeframe(timeframe) if isinstance(timeframe, str) else timeframe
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
