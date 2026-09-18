"""Signal generators for the four FLOW Edge Discovery strategy families.
Past-data only. Alerts-only, no order placement.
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
    """HTF trend following with pullback entries."""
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
    pullback_period = int(getattr(config, "pullback_ema_period", 20))
    htf_period = int(getattr(config, "htf_ema_period", 50))
    reasons = ["htf_trend_" + direction, "pullback_" + str(pullback_period)]
    params = {
        "htf_ema_period": htf_period,
        "pullback_ema_period": pullback_period,
        "atr_stop_mult": stop_mult,
        "r_multiple": r_mult,
        "pullback_buffer": buf,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp, "htf_trend", params)

def generate_orb_signal(symbol, history, timestamp, config) -> Optional[Dict[str, Any]]:
    """Session opening-range breakout."""
    if history is None or len(history) < 30:
        return None
    last = history.iloc[-1]
    close = float(last["close"])
    or_high = last.get("or_high")
    or_low = last.get("or_low")
    atr_v = last.get("atr")
    if any(v is None or pd.isna(v) for v in (or_high, or_low, atr_v)):
        return None
    or_high, or_low, atr_v = float(or_high), float(or_low), float(atr_v)
    if atr_v <= 0 or or_high <= 0 or or_low <= 0:
        return None
    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))
    r_mult = float(getattr(config, "r_multiple", 2.5))
    sig = None
    if close > or_high:
        sig = "long"
    elif close < or_low:
        sig = "short"
    if sig is None:
        return None
    sd = stop_mult * atr_v
    if sig == "long":
        sl = min(close - sd, or_low - sd * 0.5)
        tp = close + r_mult * abs(close - sl)
    else:
        sl = max(close + sd, or_high + sd * 0.5)
        tp = close - r_mult * abs(close - sl)
    orb_minutes = int(getattr(config, "orb_minutes", 60))
    reasons = ["orb_breakout_" + sig, "orb_min_" + str(orb_minutes)]
    params = {
        "orb_minutes": orb_minutes,
        "atr_stop_mult": stop_mult,
        "r_multiple": r_mult,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp, "orb", params)


def generate_vol_momentum_signal(symbol, history, timestamp, config) -> Optional[Dict[str, Any]]:
    """Volatility-adjusted momentum."""
    min_bars = max(int(getattr(config, "mom_period", 10)),
                   int(getattr(config, "vol_lookback", 100)), 14) + 5
    if history is None or len(history) < min_bars:
        return None
    last = history.iloc[-1]
    close = float(last["close"])
    mom = last.get("momentum")
    vol_pct = last.get("vol_percentile")
    atr_v = last.get("atr")
    if any(v is None or pd.isna(v) for v in (mom, vol_pct, atr_v)):
        return None
    mom, vol_pct, atr_v = float(mom), float(vol_pct), float(atr_v)
    if atr_v <= 0:
        return None
    pct_low = float(getattr(config, "vol_pct_low", 20.0))
    pct_high = float(getattr(config, "vol_pct_high", 80.0))
    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))
    r_mult = float(getattr(config, "r_multiple", 2.5))
    if vol_pct < pct_low or vol_pct > pct_high:
        return None
    sig = None
    if mom > 0:
        sig = "long"
    elif mom < 0:
        sig = "short"
    if sig is None:
        return None
    sd = stop_mult * atr_v
    if sig == "long":
        sl, tp = close - sd, close + r_mult * sd
    else:
        sl, tp = close + sd, close - r_mult * sd
    mom_period = int(getattr(config, "mom_period", 10))
    reasons = ["vol_mom_" + sig, "vol_pct_%.1f" % vol_pct]
    params = {
        "mom_period": mom_period,
        "vol_pct_low": pct_low,
        "vol_pct_high": pct_high,
        "atr_stop_mult": stop_mult,
        "r_multiple": r_mult,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp, "vol_momentum", params)

def generate_mr_regime_signal(symbol, history, timestamp, config) -> Optional[Dict[str, Any]]:
    """Mean reversion with trend/regime protection."""
    min_bars = max(int(getattr(config, "rsi_period", 14)),
                   int(getattr(config, "chop_lookback", 50)), 14) + 5
    if history is None or len(history) < min_bars:
        return None
    last = history.iloc[-1]
    close = float(last["close"])
    rsi_v = last.get("rsi")
    tr_proxy = last.get("trend_proxy")
    atr_v = last.get("atr")
    if any(v is None or pd.isna(v) for v in (rsi_v, tr_proxy, atr_v)):
        return None
    rsi_v, tr_proxy, atr_v = float(rsi_v), float(tr_proxy), float(atr_v)
    if atr_v <= 0:
        return None
    rsi_os = float(getattr(config, "rsi_oversold", 30.0))
    rsi_ob = float(getattr(config, "rsi_overbought", 70.0))
    chop_thresh = float(getattr(config, "chop_threshold", 0.25))
    stop_mult = float(getattr(config, "atr_stop_mult", 2.0))
    target_mult = float(getattr(config, "mr_target_mult", 1.5))
    if abs(tr_proxy) >= chop_thresh:
        return None
    sig = None
    if rsi_v < rsi_os:
        sig = "long"
    elif rsi_v > rsi_ob:
        sig = "short"
    if sig is None:
        return None
    sd = stop_mult * atr_v
    if sig == "long":
        sl, tp = close - sd, close + target_mult * sd
    else:
        sl, tp = close + sd, close - target_mult * sd
    rsi_period = int(getattr(config, "rsi_period", 14))
    reasons = ["mr_regime_" + sig, "rsi_%.1f" % rsi_v, "trend_%.3f" % tr_proxy]
    params = {
        "rsi_period": rsi_period,
        "rsi_oversold": rsi_os,
        "rsi_overbought": rsi_ob,
        "chop_threshold": chop_thresh,
        "atr_stop_mult": stop_mult,
        "mr_target_mult": target_mult,
    }
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp, "mr_regime", params)
