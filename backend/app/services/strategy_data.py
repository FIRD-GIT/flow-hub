"""
Data preparation: attach pre-computed indicator columns to OHLCV frames.

The backtest engine's `_frame()` preserves extra columns, so signal
generators read them directly from `history` without re-computing per candle.
All indicators use only past data (no look-ahead).
"""
import numpy as np
import pandas as pd

from app.services.strategy_indicators import (
    ema, atr, rsi, rolling_percentile, trend_proxy,
)


def prepare_data(df: pd.DataFrame, strategy: str, config: any) -> pd.DataFrame:
    """Add indicator columns required by the given strategy family."""
    result = df.copy()

    if strategy == "htf_trend":
        htf_period = int(getattr(config, "htf_ema_period", 50))
        pullback_period = int(getattr(config, "pullback_ema_period", 20))
        atr_period = int(getattr(config, "atr_period", 14))
        if len(result) > 1:
            median_interval = result.index.to_series().diff().median()
        else:
            median_interval = pd.Timedelta(hours=1)
        htf_freq = f"{max(1, int(median_interval.total_seconds() * 4 / 60))}min"
        htf_close = result["close"].resample(htf_freq).last().dropna()
        htf_ema_vals = ema(htf_close, htf_period)
        result["htf_ema"] = htf_ema_vals.reindex(result.index, method="ffill")
        result["pullback_ema"] = ema(result["close"], pullback_period)
        result["atr"] = atr(result, atr_period)

    elif strategy == "orb":
        orb_minutes = int(getattr(config, "orb_minutes", 60))
        session_start = getattr(config, "orb_session_start_utc", "14:30")
        sh, sm = map(int, session_start.split(":"))
        start_minute = sh * 60 + sm
        times = result.index
        minutes_of_day = times.hour * 60 + times.minute
        session_date = np.where(
            minutes_of_day < start_minute,
            (times - pd.Timedelta(days=1)).date,
            times.date,
        )
        in_or = (minutes_of_day >= start_minute) & (
            minutes_of_day < start_minute + orb_minutes
        )
        result["_session_date"] = session_date
        result["_in_or"] = in_or
        or_rows = result[result["_in_or"]].copy()
        if not or_rows.empty:
            or_high_map = or_rows.groupby("_session_date")["high"].max()
            or_low_map = or_rows.groupby("_session_date")["low"].min()
            or_high_map = or_rows.groupby("_session_date")["high"].max()
            or_low_map = or_rows.groupby("_session_date")["low"].min()
            result["or_high"] = result["_session_date"].map(or_high_map).ffill()
            result["or_low"] = result["_session_date"].map(or_low_map).ffill()
        else:
            result["or_high"] = np.nan
            result["or_low"] = np.nan
        result["atr"] = atr(result, 14)
        result.drop(columns=["_session_date", "_in_or"], inplace=True, errors="ignore")

    elif strategy == "vol_momentum":
        mom_period = int(getattr(config, "mom_period", 10))
        vol_lookback = int(getattr(config, "vol_lookback", 100))
        result["momentum"] = result["close"].pct_change(mom_period) * 100.0
        log_ret = np.log(result["close"] / result["close"].shift(1) + 1e-12)
        result["volatility"] = log_ret.rolling(10, min_periods=5).std()
        result["vol_percentile"] = rolling_percentile(result["volatility"], vol_lookback)
        result["atr"] = atr(result, 14)

    elif strategy == "mr_regime":
        rsi_period = int(getattr(config, "rsi_period", 14))
        chop_lookback = int(getattr(config, "chop_lookback", 50))
        result["rsi"] = rsi(result["close"], rsi_period)
        closes = result["close"].values
        result["trend_proxy"] = trend_proxy(closes, chop_lookback)
        result["atr"] = atr(result, 14)

    return result
