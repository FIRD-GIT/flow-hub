from __future__ import annotations

# ---------------------------------------------------------------------------
# F. Regime-Conditional Mean Reversion
# ---------------------------------------------------------------------------

def generate_regime_mean_rev_signal(
    symbol: str, history: pd.DataFrame, timestamp: Any, config: Any,
) -> Optional[Dict[str, Any]]:
    """Regime-conditional mean reversion.

    Only trades toward the mean when a range-like regime is active.
    Requires: RSI extreme + low trend strength + non-extreme volatility.

    Config params:
      rsi_period (int): RSI period (default 14).
      rsi_oversold (float): RSI oversold threshold (default 30).
      rsi_overbought (float): RSI overbought threshold (default 70).
      chop_threshold (float): max |trend_proxy| to allow mean reversion.
      atr_period (int): ATR period (default 14).
      atr_stop_mult (float): stop distance (default 1.5).
      mr_target_mult (float): mean-reversion target multiple (default 1.5).
      vol_exclusion_pct (int): exclude if vol percentile above this (default 90).
      mean_period (int): rolling mean period for deviation (default 50).
    """
    rsi_period = int(getattr(config, "rsi_period", 14))
    mean_period = int(getattr(config, "mean_period", 50))
    atr_period = int(getattr(config, "atr_period", 14))
    min_bars = max(rsi_period, mean_period, atr_period) + 10

    if history is None or len(history) < min_bars:
        return None

    last = history.iloc[-1]
    close = float(last["close"])
    atr_v = float(atr(history, atr_period).iloc[-1])
    if atr_v <= 0:
        return None

    rsi_v = float(rsi(history["close"], rsi_period).iloc[-1])
    rolling_mean = float(history["close"].iloc[-mean_period:].mean())

    # Trend strength (chop filter)
    from app.services.strategy_indicators import trend_proxy
    tp_arr = trend_proxy(history["close"].values, min(mean_period, 50))
    trend_str = abs(float(tp_arr[-1]))
    chop_thresh = float(getattr(config, "chop_threshold", 0.25))
    if trend_str >= chop_thresh:
        return None

    # Volatility exclusion
    vol_excl = float(getattr(config, "vol_exclusion_pct", 90.0))
    vol_lookback = int(getattr(config, "vol_lookback", 100))
    if len(history) >= vol_lookback + atr_period:
        hist_atr = atr(history, atr_period)
        current_atr = hist_atr.iloc[-1]
        window = hist_atr.iloc[-vol_lookback - 1:-1]
        vol_pct = (window < current_atr).sum() / len(window) * 100.0
        if vol_pct > vol_excl:
            return None

    rsi_os = float(getattr(config, "rsi_oversold", 30.0))
    rsi_ob = float(getattr(config, "rsi_overbought", 70.0))

    sig = None
    if rsi_v < rsi_os:
        sig = "long"
    elif rsi_v > rsi_ob:
        sig = "short"

    if sig is None:
        return None

    stop_mult = float(getattr(config, "atr_stop_mult", 1.5))
    target_mult = float(getattr(config, "mr_target_mult", 1.5))
    sd = stop_mult * atr_v
    sl = close - sd if sig == "long" else close + sd
    tp = close + target_mult * sd if sig == "long" else close - target_mult * sd

    reasons = [
        "regime_mr",
        f"rsi_{rsi_v:.1f}",
        f"trend_{trend_str:.3f}",
    ]
    params = {
        "rsi_period": rsi_period, "rsi_oversold": rsi_os,
        "rsi_overbought": rsi_ob, "chop_threshold": chop_thresh,
        "atr_stop_mult": stop_mult, "mr_target_mult": target_mult,
        "mean_period": mean_period,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp,
                        "regime_mr", params, stop_distance=sd, atr_value=atr_v)

# ---------------------------------------------------------------------------
# E. Overnight vs Regular-Session Decomposition (diagnostic)
# ---------------------------------------------------------------------------

def generate_overnight_decomposition_signal(
    symbol: str, history: pd.DataFrame, timestamp: Any, config: Any,
) -> Optional[Dict[str, Any]]:
    """Overnight vs regular-session decomposition (diagnostic only).

    Computes close-to-open and open-to-close returns. Generates directional
    signals based on overnight gap or prior trend. This is a research
    decomposition, not an automatic live strategy.

    Config params:
      session_open_hour (int): session open hour UTC (default 13 -> 13:00).
      session_close_hour (int): session close hour UTC (default 22 -> 22:00).
      mode (str): "gap_direction", "prior_trend", "overnight_long", "overnight_short".
      atr_period (int): ATR period (default 14).
      atr_stop_mult (float): stop distance (default 2.0).
      r_multiple (float): reward/risk multiple (default 2.0).
    """
    atr_period = int(getattr(config, "atr_period", 14))
    min_bars = atr_period + 10

    if history is None or len(history) < min_bars:
        return None

    last = history.iloc[-1]
    close = float(last["close"])
    atr_v = float(atr(history, atr_period).iloc[-1])
    if atr_v <= 0:
        return None

    mode = getattr(config, "mode", "gap_direction")
    session_open_h = int(getattr(config, "session_open_hour", 13))
    session_close_h = int(getattr(config, "session_close_hour", 22))

    times = history.index
    hours = times.hour

    # Identify session bars
    session_mask = (hours >= session_open_h) & (hours < session_close_h)

    sig = None
    if mode == "gap_direction":
        # Use prior close-to-open gap direction
        if len(history) >= 2:
            prev_close = float(history["close"].iloc[-2])
            open_price = float(last["open"])
            gap = open_price - prev_close
            if gap > atr_v * 0.1:
                sig = "long"
            elif gap < -atr_v * 0.1:
                sig = "short"
    elif mode == "overnight_long":
        sig = "long"
    elif mode == "overnight_short":
        sig = "short"
    elif mode == "prior_trend":
        if len(history) >= 5:
            prior_close = float(history["close"].iloc[-5])
            if close > prior_close:
                sig = "long"
            elif close < prior_close:
                sig = "short"

    if sig is None:
        return None

    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))
    r_mult = float(getattr(config, "r_multiple", 2.0))
    sd = stop_mult * atr_v
    sl = close - sd if sig == "long" else close + sd
    tp = close + r_mult * sd if sig == "long" else close - r_mult * sd

    reasons = [f"overnight_{mode}", f"session_{session_open_h}-{session_close_h}"]
    params = {
        "mode": mode,
        "session_open_hour": session_open_h,
        "session_close_hour": session_close_h,
        "atr_stop_mult": stop_mult, "r_multiple": r_mult,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp,
                        "overnight_decomp", params, stop_distance=sd, atr_value=atr_v)

# ---------------------------------------------------------------------------
# D. VWAP Directional Continuation
# ---------------------------------------------------------------------------

def generate_vwap_continuation_signal(
    symbol: str, history: pd.DataFrame, timestamp: Any, config: Any,
) -> Optional[Dict[str, Any]]:
    """VWAP directional continuation hypothesis.

    Long when price closes above VWAP + ATR fraction buffer with trend agreement.
    Short when price closes below VWAP - ATR fraction buffer with trend agreement.

    Config params:
      vwap_session_start_utc (str): "HH:MM" session start for VWAP reset.
      atr_period (int): ATR period (default 14).
      vwap_atr_fraction (float): min distance from VWAP as ATR fraction (default 0.5).
      atr_stop_mult (float): stop distance (default 2.0).
      r_multiple (float): reward/risk multiple (default 2.0).
      chop_max_crosses (int): max VWAP crosses in lookback before chop filter rejects.
      chop_lookback (int): lookback for chop filter (default 20).
      trend_filter (bool): require EMA trend agreement.
      trend_ema_period (int): EMA period for trend filter (default 50).
    """
    atr_period = int(getattr(config, "atr_period", 14))
    trend_ema_period = int(getattr(config, "trend_ema_period", 50))
    min_bars = max(atr_period + 5, trend_ema_period + 5, 30)

    if history is None or len(history) < min_bars:
        return None

    session_start = getattr(config, "vwap_session_start_utc", "00:00")
    sh, sm = map(int, session_start.split(":"))
    vwap = _compute_vwap(history, session_start_hour=sh, session_start_minute=sm)

    if vwap.isna().iloc[-1]:
        return None

    last = history.iloc[-1]
    close = float(last["close"])
    vwap_val = float(vwap.iloc[-1])
    atr_v = float(atr(history, atr_period).iloc[-1])

    if atr_v <= 0:
        return None

    # Chop filter: count VWAP crosses in lookback
    chop_max = int(getattr(config, "chop_max_crosses", 5))
    chop_look = int(getattr(config, "chop_lookback", 20))
    if len(history) >= chop_look + 1:
        recent_close = history["close"].iloc[-chop_look - 1:-1]
        recent_vwap = vwap.iloc[-chop_look - 1:-1]
        crosses = ((recent_close > recent_vwap) != (recent_close > recent_vwap).shift(1)).sum()
        if int(crosses) > chop_max:
            return None

    # Trend filter
    use_trend = bool(getattr(config, "trend_filter", False))
    if use_trend:
        trend_e = ema(history["close"], trend_ema_period).iloc[-1]
        if pd.isna(trend_e):
            return None
        trend_up = close > trend_e
    else:
        trend_up = None

    min_dist = atr_v * float(getattr(config, "vwap_atr_fraction", 0.5))
    sig = None
    if close > vwap_val + min_dist:
        if trend_up is None or trend_up:
            sig = "long"
    elif close < vwap_val - min_dist:
        if trend_up is None or not trend_up:
            sig = "short"

    if sig is None:
        return None

    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))
    r_mult = float(getattr(config, "r_multiple", 2.0))
    sd = stop_mult * atr_v
    sl = close - sd if sig == "long" else close + sd
    tp = close + r_mult * sd if sig == "long" else close - r_mult * sd

    reasons = ["vwap_continuation", f"vwap_dist_{close - vwap_val:.2f}"]
    params = {
        "vwap_session_start_utc": session_start,
        "atr_period": atr_period, "atr_stop_mult": stop_mult,
        "r_multiple": r_mult, "vwap_atr_fraction": min_dist / atr_v if atr_v > 0 else 0,
        "chop_max_crosses": chop_max,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp,
                        "vwap_continuation", params, stop_distance=sd, atr_value=atr_v)

# ---------------------------------------------------------------------------
# C. Volatility-Conditioned Opening-Range Breakout (ORB)
# ---------------------------------------------------------------------------

def generate_orb_signal(
    symbol: str, history: pd.DataFrame, timestamp: Any, config: Any,
) -> Optional[Dict[str, Any]]:
    """Volatility-conditioned opening-range breakout.

    Defines an opening range from session start, then enters on breakouts.
    Filters by volatility state (low/normal/high).

    Config params:
      orb_minutes (int): opening-range duration (default 30).
      session_start_utc (str): "HH:MM" session start.
      atr_period (int): ATR period (default 14).
      atr_stop_mult (float): stop distance (default 2.0).
      r_multiple (float): reward/risk multiple (default 2.0).
      entry_mode (str): "close_above", "close_below", or "retest".
      direction (str): "long_only", "short_only", or "both".
      vol_filter (str): "none", "exclude_low", "exclude_high", "exclude_both".
      vol_lookback (int): lookback for volatility percentile (default 100).
      vol_low_pct (int): low-vol percentile threshold (default 25).
      vol_high_pct (int): high-vol percentile threshold (default 75).
    """
    orb_minutes = int(getattr(config, "orb_minutes", 30))
    atr_period = int(getattr(config, "atr_period", 14))
    min_bars = max(orb_minutes + 20, atr_period + 10, 50)

    if history is None or len(history) < min_bars:
        return None

    last = history.iloc[-1]
    close = float(last["close"])
    atr_v = float(atr_tail(history, atr_period).iloc[-1])
    if atr_v <= 0:
        return None

    # Volatility state filter
    vol_filter = getattr(config, "vol_filter", "none")
    if vol_filter != "none":
        vol_lookback = int(getattr(config, "vol_lookback", 100))
        if len(history) >= vol_lookback + atr_period:
            hist_atr = atr_tail(history, atr_period)
            current_atr = hist_atr.iloc[-1]
            window = hist_atr.iloc[-vol_lookback - 1:-1]
            pct = (window < current_atr).sum() / len(window) * 100.0
            vol_low_pct = float(getattr(config, "vol_low_pct", 25.0))
            vol_high_pct = float(getattr(config, "vol_high_pct", 75.0))
            if vol_filter in ("exclude_low", "exclude_both") and pct < vol_low_pct:
                return None
            if vol_filter in ("exclude_high", "exclude_both") and pct > vol_high_pct:
                return None

    # Opening range levels — bounded to recent bars: the current and prior
    # session's OR bars always lie within the last few days of data, so
    # scanning a small tail keeps per-bar cost O(1) without changing results.
    session_start = getattr(config, "session_start_utc", "00:00")
    sh, sm = map(int, session_start.split(":"))
    start_min = sh * 60 + sm

    recent = history.iloc[-150:]
    times = recent.index
    minutes_of_day = times.hour * 60 + times.minute

    # Find bars within the opening range
    in_or = (minutes_of_day >= start_min) & (minutes_of_day < start_min + orb_minutes)
    session_date = np.where(
        minutes_of_day < start_min,
        (times - pd.Timedelta(days=1)).date,
        times.date,
    )

    current_session = session_date[-1]
    or_bars = recent[(in_or) & (session_date == current_session)]

    if or_bars.empty:
        # Fall back to prior session
        prior_sessions = np.unique(session_date[in_or])
        if len(prior_sessions) == 0:
            return None
        current_session = prior_sessions[-1]
        or_bars = recent[(in_or) & (session_date == current_session)]

    if or_bars.empty:
        return None

    or_high = float(or_bars["high"].max())
    or_low = float(or_bars["low"].min())

    entry_mode = getattr(config, "entry_mode", "close_above")
    direction = getattr(config, "direction", "both")

    sig = None
    if entry_mode == "close_above":
        if close > or_high and direction in ("long_only", "both"):
            sig = "long"
        elif close < or_low and direction in ("short_only", "both"):
            sig = "short"

    if sig is None:
        return None

    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))
    r_mult = float(getattr(config, "r_multiple", 2.0))
    sd = stop_mult * atr_v
    sl = close - sd if sig == "long" else close + sd
    tp = close + r_mult * sd if sig == "long" else close - r_mult * sd

    reasons = [f"orb_{orb_minutes}m", f"entry_{entry_mode}", f"dir_{direction}"]
    params = {
        "orb_minutes": orb_minutes, "session_start_utc": session_start,
        "atr_stop_mult": stop_mult, "r_multiple": r_mult,
        "entry_mode": entry_mode, "direction": direction,
        "vol_filter": vol_filter,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp,
                        "orb", params, stop_distance=sd, atr_value=atr_v)

# ---------------------------------------------------------------------------
# B. ATR-Normalised Medium-Term Breakout
# ---------------------------------------------------------------------------

def generate_atr_breakout_signal(
    symbol: str, history: pd.DataFrame, timestamp: Any, config: Any,
) -> Optional[Dict[str, Any]]:
    """ATR-normalised medium-term breakout.

    Long when a completed candle closes above the highest high of N prior bars.
    Short when a completed candle closes below the lowest low of N prior bars.

    Config params:
      lookback (int): breakout lookback (default 40).
      atr_period (int): ATR period (default 14).
      atr_stop_mult (float): stop distance in ATR multiples (default 2.0).
      r_multiple (float): reward/risk multiple (default 2.5).
      breakout_atr_fraction (float): min breakout distance as ATR fraction.
      exit_mode (str): "fixed_r" or "atr_trailing".
      time_exit_bars (int): optional time-based exit.
    """
    lookback = int(getattr(config, "lookback", 40))
    atr_period = int(getattr(config, "atr_period", 14))
    min_bars = lookback + atr_period + 5

    if history is None or len(history) < min_bars:
        return None

    last = history.iloc[-1]
    close = float(last["close"])

    atr_v = float(atr(history, atr_period).iloc[-1])
    if atr_v <= 0:
        return None

    # Breakout levels from bars strictly BEFORE the current (last) candle
    prior = history.iloc[-lookback - 1:-1]
    if len(prior) < lookback:
        return None

    hh = float(prior["high"].max())
    ll = float(prior["low"].min())

    min_frac = float(getattr(config, "breakout_atr_fraction", 0.3))
    sig = None
    if close > hh and (close - hh) >= atr_v * min_frac:
        sig = "long"
    elif close < ll and (ll - close) >= atr_v * min_frac:
        sig = "short"

    if sig is None:
        return None

    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))
    r_mult = float(getattr(config, "r_multiple", 2.5))
    sd = stop_mult * atr_v
    sl = close - sd if sig == "long" else close + sd
    tp = close + r_mult * sd if sig == "long" else close - r_mult * sd

    reasons = [f"atr_breakout_{lookback}", f"atr_stop_x{stop_mult}"]
    params = {
        "lookback": lookback, "atr_period": atr_period,
        "atr_stop_mult": stop_mult, "r_multiple": r_mult,
        "breakout_atr_fraction": min_frac,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp,
                        "atr_breakout", params, stop_distance=sd, atr_value=atr_v)

# ---------------------------------------------------------------------------
# A. Multi-Speed Volatility-Normalised Trend Following
# ---------------------------------------------------------------------------

def generate_multi_speed_trend_signal(
    symbol: str, history: pd.DataFrame, timestamp: Any, config: Any,
) -> Optional[Dict[str, Any]]:
    """Multi-speed trend following with volatility-normalised sizing.

    Combines a higher-timeframe EMA bias with a signal-timeframe EMA crossover
    or channel breakout. Position sizing is ATR-adjusted.

    Config params:
      htf_ema_period (int): higher-timeframe EMA (default 80).
      stf_fast_ema (int): signal-timeframe fast EMA (default 20).
      stf_slow_ema (int): signal-timeframe slow EMA (default 40).
      atr_period (int): ATR period (default 14).
      atr_stop_mult (float): ATR multiple for stop distance (default 2.0).
      r_multiple (float): reward/risk multiple for TP (default 2.5).
      signal_mode (str): "ema_cross" or "channel_breakout".
      channel_lookback (int): lookback for channel breakout (default 20).
      breakout_atr_fraction (float): min breakout as ATR fraction (default 0.5).
      time_exit_bars (int): max bars to hold (optional, 0 = disabled).
    """
    htf_period = int(getattr(config, "htf_ema_period", 80))
    stf_fast = int(getattr(config, "stf_fast_ema", 20))
    stf_slow = int(getattr(config, "stf_slow_ema", 40))
    atr_period = int(getattr(config, "atr_period", 14))
    min_bars = max(htf_period, stf_slow, atr_period) + 5

    if history is None or len(history) < min_bars:
        return None

    last = history.iloc[-1]
    close = float(last["close"])

    # Compute indicators on completed bars
    htf_e = ema(history["close"], htf_period)
    stf_fast_e = ema(history["close"], stf_fast)
    stf_slow_e = ema(history["close"], stf_slow)
    atr_v = float(atr(history, atr_period).iloc[-1])

    if atr_v <= 0 or pd.isna(htf_e.iloc[-1]):
        return None

    signal_mode = getattr(config, "signal_mode", "ema_cross")
    htf_bias = "up" if close > htf_e.iloc[-1] else "down"

    sig = None
    if signal_mode == "ema_cross":
        if stf_fast_e.iloc[-1] > stf_slow_e.iloc[-1] and htf_bias == "up":
            sig = "long"
        elif stf_fast_e.iloc[-1] < stf_slow_e.iloc[-1] and htf_bias == "down":
            sig = "short"
    elif signal_mode == "channel_breakout":
        lookback = int(getattr(config, "channel_lookback", 20))
        if len(history) < lookback + 1:
            return None
        prior_high = history["high"].iloc[-lookback - 1:-1].max()
        prior_low = history["low"].iloc[-lookback - 1:-1].min()
        min_frac = float(getattr(config, "breakout_atr_fraction", 0.5))
        if close > prior_high and (close - prior_high) >= atr_v * min_frac and htf_bias == "up":
            sig = "long"
        elif close < prior_low and (prior_low - close) >= atr_v * min_frac and htf_bias == "down":
            sig = "short"

    if sig is None:
        return None

    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))
    r_mult = float(getattr(config, "r_multiple", 2.5))
    sd = stop_mult * atr_v
    sl = close - sd if sig == "long" else close + sd
    tp = close + r_mult * sd if sig == "long" else close - r_mult * sd

    reasons = [
        f"multi_speed_{signal_mode}",
        f"htf_bias_{htf_bias}",
        f"stf_fast_{stf_fast}",
        f"stf_slow_{stf_slow}",
    ]
    params = {
        "htf_ema_period": htf_period, "stf_fast_ema": stf_fast,
        "stf_slow_ema": stf_slow, "atr_period": atr_period,
        "atr_stop_mult": stop_mult, "r_multiple": r_mult,
        "signal_mode": signal_mode,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp,
                        "multi_speed_trend", params, stop_distance=sd, atr_value=atr_v)

"""
Research strategy families for FLOW Hub.

Implements the six required strategy families as transparent, rule-based modules:
  A. Multi-Speed Volatility-Normalised Trend Following
  B. ATR-Normalised Medium-Term Breakout
  C. Volatility-Conditioned Opening-Range Breakout
  D. VWAP Directional Continuation
  E. Overnight vs Regular-Session Decomposition (diagnostic)
  F. Regime-Conditional Mean Reversion

Each generator returns a standard signal dict consumed by the research backtest runner.
All use only completed (past) data. No lookahead.
"""
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from app.services.strategy_indicators import ema, atr, rsi, atr_tail


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _base_signal(symbol: str, signal_type: str, entry: float,
                 stop_loss: float, take_profit: float,
                 reasons: List[str], timestamp: Any,
                 family: str, params: Dict[str, Any],
                 stop_distance: float = 0.0,
                 atr_value: float = 0.0) -> Dict[str, Any]:
    return {
        "symbol": symbol.upper(),
        "signal_type": signal_type,
        "entry": round(float(entry), 6),
        "stop_loss": round(float(stop_loss), 6),
        "take_profit": round(float(take_profit), 6),
        "confidence": 0.5,
        "smc_reasons": reasons,
        "timestamp": timestamp,
        "sweep_qualified": True,
        "sweep_side": None,
        "strategy_family": family,
        "strategy_params": params,
        "stop_distance": round(float(stop_distance), 6),
        "atr_value": round(float(atr_value), 6),
    }


def _compute_vwap(df: pd.DataFrame, session_start_hour: int = 0,
                  session_start_minute: int = 0) -> pd.Series:
    """Compute session VWAP from a configurable session start.

    Resets VWAP at each new session boundary.

    NOTE: The VWAP here is computed from 1-hour OHLC midpoint * volume.
    For US30, 'volume' in the sample data is broker tick volume, not
    exchange volume. This is a documented limitation: the resulting VWAP
    is a liquidity proxy, not a true exchange VWAP.
    """
    price = (df["high"] + df["low"] + df["close"]) / 3.0
    pv = price * df["volume"] if "volume" in df.columns else price

    times = df.index
    if not hasattr(times, "hour"):
        # Fallback if index is not datetime-like
        minutes_of_day = 0
        session_start_minutes = session_start_hour * 60 + session_start_minute
        is_new_session = True
    else:
        minutes_of_day = times.hour * 60 + times.minute
        session_start_minutes = session_start_hour * 60 + session_start_minute
        # Mark bars at exactly the session start minute as new session
        is_new_session = pd.Series(minutes_of_day == session_start_minutes, index=times)
        # If the first bar is not at the session start, treat it as the start
        # of session 0 (so the first VWAP value is valid from bar 1)
        if not is_new_session.iloc[0]:
            is_new_session.iloc[0] = True

    session_id = is_new_session.cumsum()
    cum_pv = pv.groupby(session_id).cumsum()
    if "volume" in df.columns:
        cum_vol = df["volume"].groupby(session_id).cumsum()
    else:
        cum_vol = price.groupby(session_id).cumsum()
    vwap = cum_pv / cum_vol.replace(0.0, np.nan)
    return vwap


# ---------------------------------------------------------------------------
# G. HTF Trend Following with Pullback Entries
# ---------------------------------------------------------------------------

def generate_htf_trend_signal(
    symbol: str, history: pd.DataFrame, timestamp: Any, config: Any,
) -> Optional[Dict[str, Any]]:
    min_bars = max(
        int(getattr(config, "htf_ema_period", 50)),
        int(getattr(config, "pullback_ema_period", 20)),
        int(getattr(config, "atr_period", 14)),
    ) + 5
    if history is None or len(history) < min_bars:
        return None
    last = history.iloc[-1]
    close = float(last["close"])
    htf_e = ema(history["close"], int(getattr(config, "htf_ema_period", 50)))
    pullback_e = ema(history["close"], int(getattr(config, "pullback_ema_period", 20)))
    atr_v = float(atr(history, int(getattr(config, "atr_period", 14))).iloc[-1])
    if atr_v <= 0 or pd.isna(htf_e.iloc[-1]):
        return None
    htf_ema = float(htf_e.iloc[-1])
    pullback_ema = float(pullback_e.iloc[-1])
    buf = float(getattr(config, "pullback_buffer", 0.002))
    stop_mult = float(getattr(config, "atr_stop_mult", 2.5))
    r_mult = float(getattr(config, "r_multiple", 3.0))
    sig = None
    if close > htf_ema and close <= pullback_ema * (1 + buf):
        sig = "long"
    elif close < htf_ema and close >= pullback_ema * (1 - buf):
        sig = "short"
    if sig is None:
        return None
    sd = stop_mult * atr_v
    if sig == "long":
        sl, tp = close - sd, close + r_mult * sd
    else:
        sl, tp = close + sd, close - r_mult * sd
    direction = "up" if close > htf_ema else "down"
    pullback_period = int(getattr(config, "pullback_ema_period", 20))
    htf_period = int(getattr(config, "htf_ema_period", 50))
    reasons = [f"htf_trend_{direction}", f"pullback_{pullback_period}"]
    params = {"htf_ema_period": htf_period, "pullback_ema_period": pullback_period, "atr_stop_mult": stop_mult, "r_multiple": r_mult, "pullback_buffer": buf}
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp, "htf_trend", params, stop_distance=sd, atr_value=atr_v)


# ---------------------------------------------------------------------------
# H. Volatility-Adjusted Momentum
# ---------------------------------------------------------------------------

def generate_vol_momentum_signal(
    symbol: str, history: pd.DataFrame, timestamp: Any, config: Any,
) -> Optional[Dict[str, Any]]:
    min_bars = max(int(getattr(config, "mom_period", 10)), int(getattr(config, "vol_lookback", 100)), 14) + 5
    if history is None or len(history) < min_bars:
        return None
    last = history.iloc[-1]
    close = float(last["close"])
    mom_period = int(getattr(config, "mom_period", 10))
    atr_period = int(getattr(config, "atr_period", 14))
    if len(history) < mom_period + 1:
        return None
    mom_val = (close / float(history["close"].iloc[-mom_period - 1])) - 1.0
    hist_atr = atr(history, atr_period)
    current_atr = float(hist_atr.iloc[-1])
    if current_atr <= 0:
        return None
    vol_lookback = int(getattr(config, "vol_lookback", 100))
    if len(history) < vol_lookback + atr_period:
        return None
    window = hist_atr.iloc[-vol_lookback - 1:-1]
    vol_pct = (window < current_atr).sum() / len(window) * 100.0
    pct_low = float(getattr(config, "vol_pct_low", 20.0))
    pct_high = float(getattr(config, "vol_pct_high", 80.0))
    if vol_pct < pct_low or vol_pct > pct_high:
        return None
    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))
    r_mult = float(getattr(config, "r_multiple", 2.5))
    sig = None
    if mom_val > 0: sig = "long"
    elif mom_val < 0: sig = "short"
    if sig is None: return None
    sd = stop_mult * current_atr
    if sig == "long": sl, tp = close - sd, close + r_mult * sd
    else: sl, tp = close + sd, close - r_mult * sd
    reasons = [f"vol_mom_{sig}", f"vol_pct_{vol_pct:.1f}"]
    params = {"mom_period": mom_period, "vol_pct_low": pct_low, "vol_pct_high": pct_high, "atr_stop_mult": stop_mult, "r_multiple": r_mult}
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp, "vol_momentum", params, stop_distance=sd, atr_value=current_atr)
