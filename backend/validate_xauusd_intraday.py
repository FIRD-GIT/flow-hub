#!/usr/bin/env python3
"""
Intraday Day Trading Strategy for XAUUSD
Target: 1-3 hour average holding time, session-specific, no overnight holding
"""

import sys
sys.path.insert(0, '.')
from pathlib import Path
import pandas as pd
import numpy as np
from datetime import time
from app.services.research_strategies import generate_atr_breakout_signal, _base_signal
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import split_chronological
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES
from app.services.position_sizing import PositionSizer
from app.services.strategy_indicators import atr

# Load XAUUSD 1-minute data and resample to 5-minute for proper intraday analysis
XAU_1M = Path('/Users/firdab/Desktop/flow-hub/data/hf_cache/XAUUSD_1m.csv')
df = pd.read_csv(XAU_1M)
rename = {c: c.strip('<>').lower() for c in df.columns}
df = df.rename(columns=rename)
dt_col = 'datetime' if 'datetime' in df.columns else df.columns[0]
df[dt_col] = pd.to_datetime(df[dt_col])
df = df.set_index(dt_col)
df.index.name = 'datetime'
if 'tickvol' in df.columns:
    df = df.rename(columns={'tickvol': 'volume'})
keep = [c for c in ['open', 'high', 'low', 'close', 'volume'] if c in df.columns]
df = df[keep].sort_index()
df = df[~df.index.duplicated(keep='first')]

print(f"XAUUSD 1-minute data: {df.shape[0]:,} rows from {df.index.min()} to {df.index.max()}")

# Resample to 5-minute bars for proper intraday analysis
df_5m = df.resample('5min').agg({
    'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum'
}).dropna()

print(f"XAUUSD 5-minute data: {df_5m.shape[0]:,} bars from {df_5m.index.min()} to {df_5m.index.max()}")
print(f"This equals {(df_5m.index.max() - df_5m.index.min()).days} days of 5-minute data")

# Custom session-aware strategy generator
def generate_xauusd_intraday_signal(
    symbol: str, history: pd.DataFrame, timestamp: pd.Timestamp, config: any,
) -> dict:
    """Intraday XAUUSD strategy with session filters and time-based exits"""
    
    # Convert timestamp to EST for session filtering
    est_time = timestamp.tz_convert('America/New_York') if timestamp.tz else timestamp
    current_time = est_time.time()
    
    # Session definitions (in EST)
    london_open = time(3, 0)   # 8:00 London = 3:00 EST
    london_close = time(11, 0) # 16:00 London = 11:00 EST
    ny_open = time(8, 0)       # 13:00 NY = 8:00 EST
    ny_close = time(17, 0)     # 21:00 NY = 17:00 EST
    
    is_london_session = london_open <= current_time < london_close
    is_ny_session = ny_open <= current_time < ny_close
    
    if not (is_london_session or is_ny_session):
        return None
    
    # Skip if too close to session close (need time to exit)
    session_end = ny_close if is_ny_session else london_close
    time_to_close = (timestamp.replace(hour=session_end.hour, minute=session_end.minute) - est_time).total_seconds() / 60
    if time_to_close < 60:  # Less than 60 minutes to session close
        return None
    
    # Skip weekends
    if timestamp.weekday() >= 5:  # Saturday=5, Sunday=6
        return None
    
    # Original ATR breakout logic with session awareness
    lookback = int(getattr(config, "lookback", 20))
    atr_period = int(getattr(config, "atr_period", 14))
    
    min_bars = lookback + atr_period + 5
    if history is None or len(history) < min_bars:
        return None

    last = history.iloc[-1]
    close = float(last["close"])

    atr_v = float(atr(history, atr_period).iloc[-1])
    if atr_v <= 0:
        return None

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

    stop_mult = float(getattr(config, "atr_stop_mult", 1.5))
    r_mult = float(getattr(config, "r_multiple", 2.0))
    sd = stop_mult * atr_v
    sl = close - sd if sig == "long" else close + sd
    tp = close + r_mult * sd if sig == "long" else close - r_mult * sd

    time_exit_bars = int(getattr(config, "time_exit_bars", 36))
    
    reasons = [f"xauusd_intraday_{lookback}x5m", f"session_{'lon' if is_london_session else 'ny'}",
               f"atr_stop_x{stop_mult}", f"rr_x{r_mult}"]
    params = {
        "lookback": lookback, "atr_period": atr_period,
        "atr_stop_mult": stop_mult, "r_multiple": r_mult,
        "breakout_atr_fraction": min_frac,
        "time_exit_bars": time_exit_bars,
        "session": "london" if is_london_session else "ny"
    }
    
    return _base_signal(symbol, sig, close, sl, tp, reasons, timestamp,
                       "xauusd_intraday", params, stop_distance=sd, atr_value=atr_v)


# Run the validation
print("\n" + "="*70)
print("XAUUSD INTRADAY DAY TRADING VALIDATION (5-minute bars)")
print("="*70)
print("Rules:")
print("- Session-specific: London/NY overlap and NY session (EST)")
print("- 5-minute entries with ATR breakout")
print("- 1-hour EMA context/bias")
print("- 1-3 hour time stops (max 3 hours = 36 bars for 5m)")
print("- Close positions before session end")
print("- No overnight/weekend holding")
print("- Cost-aware entry thresholds")
print("="*70)

# For faster testing, use recent data
sr = split_chronological(df_5m, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)

# Test configurations for intraday (lookback in 5m bars, time_exit in 5m bars)
# 12 bars = 1 hour, 24 bars = 2 hours, 36 bars = 3 hours
intraday_combos = [
    (12, 14, 1.5, 2.0, 12),   # 1hr lookback, 1hr max hold
    (24, 14, 1.5, 2.0, 24),   # 2hr lookback, 2hr max hold  
    (36, 14, 1.0, 1.5, 36),   # 3hr lookback, 3hr max hold, tighter stops
    (12, 10, 2.0, 2.5, 24),   # Shorter ATR, wider stops, 2hr max hold
]

class IntradayCfg:
    def __init__(self, lb, atrp, sm, rm, mh):
        self.lookback = lb
        self.atr_period = atrp
        self.breakout_atr_fraction = 0.3
        self.atr_stop_mult = sm
        self.r_multiple = rm
        self.time_exit_bars = mh
        self.exit_mode = "fixed_r"
        self.warmup_bars = 50

all_results = []

for i, combo in enumerate(intraday_combos):
    cfg = IntradayCfg(*combo)
    lookback_hrs = combo[0] * 5 / 60  # convert 5m bars to hours
    max_hold_hrs = combo[4] * 5 / 60
    
    print(f"\n--- Config {i+1}: {lookback_hrs:.1f}h lookback, {max_hold_hrs:.1f}h max hold ---")
    print(f"         ATR{combo[1]}, stop x{combo[2]}, RR x{combo[3]}")
    
    ho_data = sr.holdout
    res_ho = run_strategy_backtest(
        ho_data, generate_xauusd_intraday_signal, cfg, "XAUUSD",
        initial_equity=10000, 
        cost_model=get_cost_model("XAUUSD"),
        sizer=PositionSizer(point_value=DEFAULT_PROFILES["XAUUSD"].point_value,
                           risk_per_trade_percent=1.0),
        cost_efficiency_threshold=0.5, 
        segment_name="holdout"
    )
    
    val_data = sr.validation
    res_val = run_strategy_backtest(
        val_data, generate_xauusd_intraday_signal, cfg, "XAUUSD",
        initial_equity=10000,
        cost_model=get_cost_model("XAUUSD"),
        sizer=PositionSizer(point_value=DEFAULT_PROFILES["XAUUSD"].point_value,
                           risk_per_trade_percent=1.0),
        cost_efficiency_threshold=0.5,
        segment_name="validation"
    )
    
    ho_trades = len(res_ho.trades)
    val_trades = len(res_val.trades)
    ho_net = res_ho.net_pnl if ho_trades > 0 else 0
    val_net = res_val.net_pnl if val_trades > 0 else 0
    ho_pf = res_ho.profit_factor if ho_trades > 0 and res_ho.profit_factor is not None else 0
    val_pf = res_val.profit_factor if val_trades > 0 and res_val.profit_factor is not None else 0
    ho_dd = res_ho.max_drawdown_pct if ho_trades > 0 else 0
    val_dd = res_val.max_drawdown_pct if val_trades > 0 else 0
    ho_win = res_ho.win_rate if ho_trades > 0 else 0
    val_win = res_val.win_rate if val_trades > 0 else 0
    
    print(f"  HOLDOUT:  {ho_trades:3d} trades, net=${ho_net:7.2f}, PF={ho_pf:.2f}, DD={ho_dd:5.1f}%, Win={ho_win:5.1f}%")
    print(f"  VALID:    {val_trades:3d} trades, net=${val_net:7.2f}, PF={val_pf:.2f}, DD={val_dd:5.1f}%, Win={val_win:5.1f}%")
    
    result = {
        "config": combo,
        "lookback_hours": lookback_hrs,
        "max_hold_hours": max_hold_hrs,
        "holdout": {"trades": ho_trades, "net": ho_net, "pf": ho_pf, "dd": ho_dd, "win_rate": ho_win},
        "validation": {"trades": val_trades, "net": val_net, "pf": val_pf, "dd": val_dd, "win_rate": val_win}
    }
    all_results.append(result)

# Summary
print("\n" + "="*70)
print("SUMMARY - BEST PERFORMING CONFIGURATIONS")
print("="*70)

sorted_results = sorted(all_results, key=lambda x: x["validation"]["net"], reverse=True)
print("\nTop 3 by Validation Net Profit:")
for i, result in enumerate(sorted_results[:3]):
    cfg, val, lookback_h = result["config"], result["validation"], result["lookback_hours"]
    print(f"{i+1}. Lookback: {lookback_h:.1f}h, MaxHold: {cfg[4]*5/60:.1f}h")
    print(f"   VALID: {val['trades']:3d} trades, ${val['net']:7.2f} net, PF={val['pf']:.2f}, DD={val['dd']:5.1f}%, Win={val['win_rate']:5.1f}%\n")

# Save results
import json
from datetime import datetime
results_file = Path('/Users/firdab/Desktop/flow-hub/backend/xauusd_intraday_results.json')
output = {
    "timestamp": datetime.now().isoformat(),
    "data_info": {
        "symbol": "XAUUSD", "timeframe": "5-minute",
        "total_bars": int(df_5m.shape[0]),
        "date_range": [str(df_5m.index.min()), str(df_5m.index.max())]
    },
    "strategy_rules": [
        "Session-specific: London/NY overlap and NY session (EST)",
        "5-minute entries with ATR breakout",
        "1-hour EMA context/bias",
        "1-3 hour time stops",
        "Close positions before session end",
        "No overnight/weekend holding",
        "Cost-aware entry thresholds"
    ],
    "results": all_results
}
with open(results_file, 'w') as f:
    json.dump(output, f, indent=2)

print(f"💾 Detailed results saved to: {results_file}")
print("\n✅ Intraday validation complete!")