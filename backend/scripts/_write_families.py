#!/usr/bin/env python3
"""Write strategy_families.py cleanly."""
import os

CONTENT = '''"""
Signal generators for the four FLOW Edge Discovery strategy families.

Each generator consumes only information available through `timestamp`
(past-data only, no look-ahead). They read pre-computed indicator columns
from the history DataFrame (attached by strategy_data.prepare_data).

All return a signal dict matching the engine's expected shape, or None.
"""
from typing import Any, Dict, Optional

import pandas as pd


def _base_signal(symbol, signal_type, entry, stop_loss, take_profit,
                 reasons, timestamp, family, params):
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
    }


def generate_htf_trend_signal(symbol, history, timestamp, config) -> Optional[Dict[str, Any]]:
    """Higher-timeframe trend following with pullback entries."""
    min_bars = max(
        int(getattr(config, "htf_ema_period", 50)),
        int(getattr(config, "pullback_ema_period", 20)),
        int(getattr(config, "atr_period", 14)),
    ) + 5
    if history is None or len(history) < min_bars:
        return None
    last = history.iloc[-1]
    close = float(last["close"])
    htf_ema = last.get("htf_ema")
    pullback_ema = last.get("pullback_ema")
    atr_v = last.get("atr")
    if any(v is None or pd.isna(v) for v in (htf_ema, pullback_ema, atr_v)):
        return None
    htf_ema, pullback_ema, atr_v = float(htf_ema), float(pullback_ema), float(atr_v)
    if atr_v <= 0:
        return None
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
    reasons = [f"htf_trend_{direction}", f"pullback_{int(getattr(config, \'pullback_ema_period\', 20))}"]
    params = {
        "htf_ema_period": int(getattr(config, "htf_ema_period", 50)),
        "pullback_ema_period": int(getattr(config, "pullback_ema_period", 20)),
        "atr_stop_mult": stop_mult, "r_multiple": r_mult, "pullback_buffer": buf,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp, "htf_trend", params)
'''

os.makedirs('app/services', exist_ok=True)
with open('app/services/strategy_families.py', 'w') as f:
    f.write(CONTENT)
print(f"Written part 1: {len(CONTENT)} bytes")
