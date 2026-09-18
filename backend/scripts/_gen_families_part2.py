#!/usr/bin/env python3
"""Append ORB, vol_momentum, mr_regime to strategy_families.py."""
import os

def w(f, line=""):
    f.write(line + "\n")

def gen():
    path = "app/services/strategy_families.py"
    with open(path, "a") as f:
        w(f)
        w(f, "def generate_orb_signal(symbol, history, timestamp, config) -> Optional[Dict[str, Any]]:")
        w(f, '    """Session opening-range breakout."""')
        w(f, "    if history is None or len(history) < 30:")
        w(f, "        return None")
        w(f, '    last = history.iloc[-1]')
        w(f, '    close = float(last["close"])')
        w(f, '    or_high = last.get("or_high")')
        w(f, '    or_low = last.get("or_low")')
        w(f, '    atr_v = last.get("atr")')
        w(f, "    if any(v is None or pd.isna(v) for v in (or_high, or_low, atr_v)):")
        w(f, "        return None")
        w(f, "    or_high, or_low, atr_v = float(or_high), float(or_low), float(atr_v)")
        w(f, "    if atr_v <= 0 or or_high <= 0 or or_low <= 0:")
        w(f, "        return None")
        w(f, '    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))')
        w(f, '    r_mult = float(getattr(config, "r_multiple", 2.5))')
        w(f, "    sig = None")
        w(f, "    if close > or_high:")
        w(f, '        sig = "long"')
        w(f, "    elif close < or_low:")
        w(f, '        sig = "short"')
        w(f, "    if sig is None:")
        w(f, "        return None")
        w(f, "    sd = stop_mult * atr_v")
        w(f, '    if sig == "long":')
        w(f, "        sl = min(close - sd, or_low - sd * 0.5)")
        w(f, "        tp = close + r_mult * abs(close - sl)")
        w(f, "    else:")
        w(f, "        sl = max(close + sd, or_high + sd * 0.5)")
        w(f, "        tp = close - r_mult * abs(close - sl)")
        w(f, '    orb_minutes = int(getattr(config, "orb_minutes", 60))')
        w(f, '    reasons = ["orb_breakout_" + sig, "orb_min_" + str(orb_minutes)]')
        w(f, "    params = {")
        w(f, '        "orb_minutes": orb_minutes,')
        w(f, '        "atr_stop_mult": stop_mult,')
        w(f, '        "r_multiple": r_mult,')
        w(f, "    }")
        w(f, '    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp, "orb", params)')
        w(f)

if __name__ == "__main__":
    gen()
