"""
Strategy indicator helpers for FLOW Edge Discovery.
Pure functions over OHLCV Series/DataFrames. No look-ahead.
"""
import numpy as np
import pandas as pd


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low - close.shift(1)).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / period, adjust=False).mean()


def atr_tail(df: pd.DataFrame, period: int = 14, tail: int = 600) -> pd.Series:
    """Bounded-window ATR series, numerically identical to full-history ATR.

    ATR uses ewm(alpha=1/period, adjust=False); the recursive weight of a bar
    n steps back is (1 - 1/period)^n. For period=14 and tail=600 this is
    below 1e-18, so the bounded result equals the full-history result to
    floating-point precision. The extra leading bar preserves the first TR.
    """
    if len(df) > tail:
        df = df.iloc[-(tail + 1):]
    return atr(df, period)


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-12)
    return 100.0 - (100.0 / (1.0 + rs))


def rolling_percentile(series: pd.Series, window: int) -> pd.Series:
    """Rolling percentile rank (0-100) of the current value within `window`."""
    min_p = max(5, window // 4)

    def _rank(s):
        if len(s) == 0:
            return 50.0
        return (s < s.iloc[-1]).sum() / len(s) * 100.0

    return series.rolling(window, min_periods=min_p).apply(_rank, raw=False)


def trend_proxy(closes: np.ndarray, lookback: int) -> np.ndarray:
    """Normalised linear-slope trend proxy in [-1, 1]. Per-bar, past-only."""
    n = len(closes)
    out = np.zeros(n)
    for i in range(lookback, n):
        seg = closes[i - lookback: i + 1]
        xs = np.arange(len(seg))
        x_mean, y_mean = xs.mean(), seg.mean()
        denom = float(np.sum((xs - x_mean) ** 2))
        slope = float(np.sum((xs - x_mean) * (seg - y_mean)) / denom) if denom > 0 else 0.0
        norm = slope / (abs(y_mean) + 1e-12) * len(seg)
        out[i] = float(max(-1.0, min(1.0, norm * 5.0)))
    return out
