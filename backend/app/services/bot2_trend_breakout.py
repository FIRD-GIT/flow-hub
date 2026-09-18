"""
Bot 2 — Trend Breakout strategy family.

A rule-based Donchian-channel breakout system with ATR-based stops and
fixed-R targets. Designed to complement Bot 1 (SMC mean-reversion/sweep logic)
by capturing directional momentum rather than mean-reversion.

Entry: LONG when close > N-bar highest high; SHORT when close < N-bar lowest low.
Exit:  ATR-based stop loss + fixed R-multiple take-profit.

Alerts-only / paper-trading only: computes signals, never places orders.
"""
from typing import Any, Dict, Optional

import pandas as pd


def _atr(df: pd.DataFrame, period: int = 14) -> float:
    """Wilder-style ATR computed only on completed bars. Last ATR value."""
    if len(df) < period + 1:
        if len(df) < 2:
            return 0.0
        seg = df["high"] - df["low"]
        return float(seg.iloc[-min(20, len(seg)):].mean())
    high = df["high"].values
    low = df["low"].values
    close = df["close"].values
    trs = []
    for i in range(1, len(df)):
        tr = max(high[i] - low[i],
                 abs(high[i] - close[i - 1]),
                 abs(low[i] - close[i - 1]))
        trs.append(tr)
    if len(trs) < period:
        return float(sum(trs) / len(trs)) if trs else 0.0
    atr = sum(trs[:period]) / period
    for tr in trs[period:]:
        atr = (atr * (period - 1) + tr) / period
    return float(atr)


def generate_signal(
    symbol: str,
    history: pd.DataFrame,
    timestamp,
    config: Optional[Any] = None,
) -> Optional[Dict[str, Any]]:
    """Generate a trend-breakout signal from information available through
    `timestamp` only. Mirrors the SMC signal shape so the backtest engine can
    consume either strategy uniformly.

    Config attributes (defaults):
      bot2_lookback (int): Donchian lookback in bars (20).
      bot2_atr_period (int): ATR period for stop sizing (14).
      bot2_r_multiple (float): reward/risk multiple for TP (3.0).
      bot2_atr_stop_mult (float): ATR multiple for stop distance (2.0).
      bot2_use_session (bool): gate entries to session windows (True).
      session_windows: optional list of (start_min, end_min, tz) tuples.
    """
    lookback = int(getattr(config, "bot2_lookback", 20)) if config else 20
    atr_period = int(getattr(config, "bot2_atr_period", 14)) if config else 14
    r_mult = float(getattr(config, "bot2_r_multiple", 3.0)) if config else 3.0
    atr_stop_mult = float(getattr(config, "bot2_atr_stop_mult", 2.0)) if config else 2.0
    use_session = bool(getattr(config, "bot2_use_session", True)) if config else True

    min_bars = max(lookback + 1, atr_period + 2, 26)
    if history is None or len(history) < min_bars:
        return None

    if use_session:
        windows = getattr(config, "session_windows", None)
        if windows and not _session_ok(timestamp, windows):
            return None

    # Donchian levels from bars strictly BEFORE the current (last) candle.
    prior = history.iloc[-(lookback + 1):-1]
    if len(prior) < lookback:
        return None
    upper = float(prior["high"].max())
    lower = float(prior["low"].min())
    last = history.iloc[-1]
    close = float(last["close"])

    signal_type = None
    if close > upper:
        signal_type = "long"
    elif close < lower:
        signal_type = "short"
    else:
        return None

    entry = close
    atr = _atr(history.iloc[:-1], atr_period)
    if atr <= 0:
        return None
    stop_dist = atr_stop_mult * atr
    if signal_type == "long":
        stop_loss = entry - stop_dist
        take_profit = entry + r_mult * stop_dist
    else:
        stop_loss = entry + stop_dist
        take_profit = entry - r_mult * stop_dist

    return {
        "symbol": symbol.upper(),
        "signal_type": signal_type,
        "entry": round(entry, 6),
        "stop_loss": round(stop_loss, 6),
        "take_profit": round(take_profit, 6),
        "confidence": 0.5,
        "smc_reasons": [f"bot2_breakout_{lookback}"],
        "timestamp": timestamp,
        "sweep_qualified": True,
        "sweep_side": None,
        "bot2_lookback": lookback,
        "bot2_atr_period": atr_period,
        "bot2_r_multiple": r_mult,
        "bot2_atr_stop_mult": atr_stop_mult,
        "bot2_atr_value": round(atr, 6),
    }


def _session_ok(timestamp, windows) -> bool:
    """Return True if timestamp falls inside any session window. Mirrors the
    engine's _is_session_allowed (UTC-minute windows; optional tz conversion)."""
    from datetime import timezone
    from zoneinfo import ZoneInfo

    if not windows:
        return True
    for window in windows:
        start_min, end_min = window[0], window[1]
        if len(window) >= 3 and window[2] and str(window[2]) != "UTC":
            try:
                local = timestamp.replace(tzinfo=timezone.utc).astimezone(
                    ZoneInfo(str(window[2])))
                minute_of_day = local.hour * 60 + local.minute
            except Exception:
                minute_of_day = timestamp.hour * 60 + timestamp.minute
        else:
            minute_of_day = timestamp.hour * 60 + timestamp.minute
        if start_min < end_min:
            if start_min <= minute_of_day < end_min:
                return True
        else:
            if minute_of_day >= start_min or minute_of_day < end_min:
                return True
    return False
