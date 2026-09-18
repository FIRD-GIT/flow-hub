"""
SMC analysis helpers used by the scheduled 15-minute trading scan.

- analyze_structure():  HH/HL (uptrend) / LH/LL (downtrend) market structure.
- analyze_liquidity():  recent liquidity sweeps through support/resistance.
- compute_bias():       combine structure + liquidity into a directional bias.
- build_signal():       produce an alerts-only signal dict for a valid setup.

Alerts-only / paper-trading only: these functions compute signals and never
place orders or access any exchange account.
"""

from typing import Any, Dict, Optional

import pandas as pd

from app.utils.clock import naive_utcnow


def analyze_structure(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Classify the last swing points as HH/HL (uptrend), LH/LL (downtrend),
    or ranging. Returns trend plus the latest OHLC levels.
    """
    result = {
        "trend": "unknown",
        "last_high": None,
        "last_low": None,
        "last_close": None,
    }
    if df is None or len(df) < 20:
        return result

    highs = df["high"].values
    lows = df["low"].values
    closes = df["close"].values

    swing_highs, swing_lows = [], []
    for i in range(5, len(highs) - 5):
        if highs[i] == highs[i - 5:i + 6].max():
            swing_highs.append(i)
        if lows[i] == lows[i - 5:i + 6].min():
            swing_lows.append(i)

    trend = "ranging"
    if len(swing_highs) >= 2 and len(swing_lows) >= 2:
        recent_highs = [highs[i] for i in swing_highs[-3:]]
        recent_lows = [lows[i] for i in swing_lows[-3:]]

        hh = recent_highs[-1] > recent_highs[-2]
        hl = recent_lows[-1] > recent_lows[-2]
        lh = recent_highs[-1] < recent_highs[-2]
        ll = recent_lows[-1] < recent_lows[-2]

        if hh and hl:
            trend = "uptrend"
        elif lh and ll:
            trend = "downtrend"

    result.update(
        {
            "trend": trend,
            "last_high": float(highs[-1]),
            "last_low": float(lows[-1]),
            "last_close": float(closes[-1]),
        }
    )
    return result


def analyze_liquidity(df: pd.DataFrame, lookback: int = 20) -> Dict[str, Any]:
    """
    Detect liquidity sweeps against levels from COMPLETED PRIOR candles only.

    For each evaluated candle i (the most recent `lookback` candles), the
    sweepable resistance is the highest high and the sweepable support the
    lowest low of the `lookback` candles strictly BEFORE i (i-lookback..i-1).
    The evaluated candle never contributes to its own level, so a candle can
    never sweep a threshold it helped define. (The pre-repair implementation
    included the evaluated candle in the level window, which made the sweep
    condition mathematically unsatisfiable and recent_sweep always False.)

    - bullish sweep (sell-side liquidity grab): wick strictly below the prior
      support, closing back above it -> long-continuation evidence.
    - bearish sweep (buy-side liquidity grab): wick strictly above the prior
      high, closing back below it -> short-continuation evidence.
    A wick beyond the level is required AND the close/rejection confirmation
    is required; closes beyond the level are breakouts, not sweeps.

    Signal timing: only candles present in `df` are examined; callers slice
    `df` to completed candles, so the last candle is the newest completed
    candle and no future candle can contribute.
    """
    result = {
        "buy_side_sweeps": 0,
        "sell_side_sweeps": 0,
        "recent_sweep": False,
        "last_candle_bullish_sweep": False,
        "last_candle_bearish_sweep": False,
    }
    if df is None or len(df) < lookback + 1:
        return result

    highs = df["high"].values
    lows = df["low"].values
    closes = df["close"].values
    last_index = len(df) - 1

    for i in range(max(lookback, last_index - lookback + 1), len(df)):
        prior_high = highs[i - lookback:i].max()
        prior_low = lows[i - lookback:i].min()
        bullish = bool(lows[i] < prior_low and closes[i] > prior_low)
        bearish = bool(highs[i] > prior_high and closes[i] < prior_high)
        if bullish:
            result["sell_side_sweeps"] += 1
        if bearish:
            result["buy_side_sweeps"] += 1
        if i == last_index:
            result["last_candle_bullish_sweep"] = bullish
            result["last_candle_bearish_sweep"] = bearish

    result["recent_sweep"] = (
        result["buy_side_sweeps"] > 0 or result["sell_side_sweeps"] > 0
    )
    return result


def compute_bias(structure: Dict[str, Any], liquidity: Dict[str, Any]) -> str:
    """
    Directional bias from market structure, optionally reinforced by a
    liquidity sweep. Returns 'long' | 'short' | 'neutral'.
    """
    trend = structure.get("trend")
    sweep = liquidity.get("recent_sweep", False)

    if trend == "uptrend":
        return "long"
    if trend == "downtrend":
        return "short"

    # Ranging: only act if there is a clear liquidity sweep history
    if sweep:
        buy = liquidity.get("buy_side_sweeps", 0)
        sell = liquidity.get("sell_side_sweeps", 0)
        if buy > sell:
            return "long"
        if sell > buy:
            return "short"

    return "neutral"


def build_signal(
    symbol: str,
    df: pd.DataFrame,
    structure: Dict[str, Any],
    liquidity: Dict[str, Any],
    bias: str,
    current_price: Optional[float] = None,
    require_liquidity_sweep: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Build an alerts-only signal dict for a valid setup, or None if neutral.

    Populated Signal fields: symbol, signal_type, entry, stop_loss,
    take_profit, confidence, outcome, timestamp, smc_reasons.
    """
    if bias == "neutral":
        return None
    if require_liquidity_sweep and not liquidity.get("recent_sweep", False):
        return None

    if current_price is None:
        if df is None or df.empty:
            return None
        current_price = float(df["close"].iloc[-1])

    entry = float(current_price)
    if bias == "long":
        signal_type = "long"
        stop_loss = entry * 0.995  # 0.5% below entry
        take_profit = entry * 1.02  # 2:1 R:R-ish for paper tracking
    else:
        signal_type = "short"
        stop_loss = entry * 1.005  # 0.5% above entry
        take_profit = entry * 0.98

    confidence = 0.5 + (0.1 if liquidity.get("recent_sweep", False) else 0.0)

    smc_reasons = [f"structure_{structure.get('trend', 'unknown')}"]
    if liquidity.get("recent_sweep", False):
        side = "sell" if liquidity.get("sell_side_sweeps", 0) > 0 else "buy"
        smc_reasons.append(f"liquidity_sweep:{side}")

    return {
        "symbol": symbol.upper(),
        "signal_type": signal_type,
        "entry": round(entry, 6),
        "stop_loss": round(stop_loss, 6),
        "take_profit": round(take_profit, 6),
        "confidence": round(confidence, 3),
        "smc_reasons": smc_reasons,
        "timestamp": naive_utcnow(),
    }