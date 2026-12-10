"""Closed-candle XAUUSD breakout signal detection."""

import math
from dataclasses import dataclass
from datetime import datetime, timezone

import pandas as pd


@dataclass(frozen=True)
class NativeBreakoutSignal:
    candle_timestamp: str
    price: float
    stop_loss: float
    take_profit: float


def detect_latest_breakout(
    frame: pd.DataFrame | None,
    *,
    now: datetime | None = None,
) -> NativeBreakoutSignal | None:
    """Detect the specified long breakout on the latest fully closed 15m bar."""
    required = {"high", "low", "close"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        return None

    bars = frame.loc[:, ["high", "low", "close"]].copy()
    for column in required:
        bars[column] = pd.to_numeric(bars[column], errors="coerce")

    timestamps = pd.to_datetime(bars.index, utc=True, errors="coerce")
    current_time = pd.Timestamp(now or datetime.now(timezone.utc))
    if current_time.tzinfo is None:
        current_time = current_time.tz_localize("UTC")
    else:
        current_time = current_time.tz_convert("UTC")

    bars.index = timestamps
    closed_mask = timestamps + pd.Timedelta(minutes=15) <= current_time
    bars = bars.loc[closed_mask].dropna(subset=["high", "low", "close"])
    if len(bars) < 50:
        return None

    high = bars["high"]
    low = bars["low"]
    close = bars["close"]
    prior_20_high = high.shift(1).rolling(20).max()
    previous_20_high = prior_20_high.shift(1)
    ema_50 = close.ewm(span=50, adjust=False).mean()
    previous_close = close.shift(1)

    current_close = close.iloc[-1]
    breakout_level = prior_20_high.iloc[-1]
    if (
        pd.isna(breakout_level)
        or pd.isna(previous_20_high.iloc[-1])
        or pd.isna(previous_close.iloc[-1])
        or current_close <= breakout_level
        or previous_close.iloc[-1] > previous_20_high.iloc[-1]
        or current_close <= ema_50.iloc[-1]
    ):
        return None

    previous_close_series = close.shift(1)
    true_range = pd.concat(
        [
            high - low,
            (high - previous_close_series).abs(),
            (low - previous_close_series).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr_14 = true_range.rolling(14).mean().iloc[-1]
    swing_low = low.shift(1).rolling(6).min().iloc[-1]
    if pd.isna(atr_14) or pd.isna(swing_low):
        return None

    price = float(current_close)
    if not all(
        math.isfinite(value)
        for value in (price, float(atr_14), float(swing_low))
    ):
        return None
    stop_loss = float(swing_low - 0.5 * atr_14)
    if stop_loss <= 0 or stop_loss >= price:
        return None

    candle_timestamp = bars.index[-1]
    if candle_timestamp.tzinfo is None:
        candle_timestamp = candle_timestamp.tz_localize("UTC")
    else:
        candle_timestamp = candle_timestamp.tz_convert("UTC")

    return NativeBreakoutSignal(
        candle_timestamp=candle_timestamp.isoformat().replace("+00:00", "Z"),
        price=price,
        stop_loss=stop_loss,
        take_profit=price + 2.0 * (price - stop_loss),
    )
