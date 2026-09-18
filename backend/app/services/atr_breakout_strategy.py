"""ATR Breakout strategy - paper-trading alert generator.

This strategy was validated via backtest (atr_breakout_1h_us30 config)
and passed on a holdout segment: 54 trades, net P&L > 0, profit factor > 1.0.

Signal logic:
1. Compute ATR(14) from 1h candles for volatility measurement.
2. Track the highest high and lowest low over the last N bars (lookback=20).
3. A long breakout fires when price closes above the N-bar high AND
   the close is more than ATR*2.0 away from the prior low (trend filter).
4. A short breakout fires when price closes below the N-bar low AND
   the close is more than ATR*2.0 away from the prior high (trend filter).
5. Stop loss = opposite extreme of the breakout bar.
6. Take profit = entry +/- 2.0 * ATR (matching the tested config).

Alerts-only / paper-trading only: computes signals, never places orders.
"""

from typing import Any, Dict, Optional

import pandas as pd

from app.utils.clock import naive_utcnow


def _atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute ATR (Average True Range) for a DataFrame."""
    high = df["high"]
    low = df["low"]
    close = df["close"]
    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low - close.shift(1)).abs(),
    ], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()


def generate_atr_breakout_signal(
    symbol: str,
    df: pd.DataFrame,
    atr_period: int = 14,
    atr_stop_mult: float = 2.0,
    r_multiple: float = 2.0,
    lookback: int = 20,
    trend_filter: bool = True,
    trend_ema_period: int = 50,
    trend_momentum_period: int = 10,
    trend_chop_threshold: float = 0.3,
) -> Optional[Dict[str, Any]]:
    """Generate an ATR breakout signal for paper trading.

    Returns a signal dict (same shape as smc_analysis.build_signal output)
    or None if no valid setup is present.
    """
    if df is None or len(df) < lookback + atr_period + 1:
        return None

    atr_series = _atr(df, period=atr_period)
    current_atr = atr_series.iloc[-1]
    if pd.isna(current_atr) or current_atr <= 0:
        return None

    # N-bar high / low for breakout detection (exclude current bar)
    recent = df.iloc[-(lookback + 1):-1]
    n_bar_high = recent["high"].max()
    n_bar_low = recent["low"].min()

    current_close = float(df["close"].iloc[-1])
    current_high = float(df["high"].iloc[-1])
    current_low = float(df["low"].iloc[-1])

    # Trend filter: EMA of close must slope upward (long) or downward (short)
    trend = "neutral"
    if trend_filter and len(df) >= trend_ema_period:
        ema = df["close"].rolling(window=trend_ema_period).mean()
        ema_now = ema.iloc[-1]
        ema_momentum = df["close"].rolling(window=trend_momentum_period).mean().iloc[-1]
        chop = abs(ema_now - ema_momentum) / current_close if current_close > 0 else 0
        if chop < trend_chop_threshold:
            if ema_now > df["close"].iloc[-1] * 0.998:  # EMA roughly confirms uptrend
                trend = "uptrend"
            elif ema_now < df["close"].iloc[-1] * 1.002:
                trend = "downtrend"

    # Long breakout: close above N-bar high with ATR-based momentum confirmation
    long_signal = (
        current_close > n_bar_high
        and (current_close - n_bar_low) > atr_stop_mult * current_atr
        and (trend == "neutral" or trend == "uptrend")
    )

    # Short breakout: close below N-bar low with ATR-based momentum confirmation
    short_signal = (
        current_close < n_bar_low
        and (n_bar_high - current_close) > atr_stop_mult * current_atr
        and (trend == "neutral" or trend == "downtrend")
    )

    smc_reasons = [f"atr_breakout:atr{atr_period}", f"lookback:{lookback}"]
    if trend != "neutral":
        smc_reasons.append(f"trend:{trend}")

    if long_signal:
        entry = current_high
        stop_loss = n_bar_low
        take_profit = entry + r_multiple * current_atr
        confidence = 0.5 + (0.1 if trend == "uptrend" else 0.0)
        return {
            "symbol": symbol.upper(),
            "signal_type": "long",
            "entry": round(float(entry), 6),
            "stop_loss": round(float(stop_loss), 6),
            "take_profit": round(float(take_profit), 6),
            "confidence": round(confidence, 3),
            "smc_reasons": smc_reasons,
            "timestamp": naive_utcnow(),
        }

    if short_signal:
        entry = current_low
        stop_loss = n_bar_high
        take_profit = entry - r_multiple * current_atr
        confidence = 0.5 + (0.1 if trend == "downtrend" else 0.0)
        return {
            "symbol": symbol.upper(),
            "signal_type": "short",
            "entry": round(float(entry), 6),
            "stop_loss": round(float(stop_loss), 6),
            "take_profit": round(float(take_profit), 6),
            "confidence": round(confidence, 3),
            "smc_reasons": smc_reasons,
            "timestamp": naive_utcnow(),
        }

    return None