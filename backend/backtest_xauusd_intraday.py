#!/usr/bin/env python3
"""
Optimized XAUUSD Intraday Day Trading Backtester
Profile: 1-3 hour holding, session-specific, no overnight, cost-aware, limited trades/session
"""
import sys, json, time
sys.path.insert(0, '.')
from pathlib import Path
from datetime import datetime, time as DTime, timedelta
import numpy as np
import pandas as pd
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES
from app.services.position_sizing import PositionSizer

OUT = Path('/Users/firdab/Desktop/flow-hub/backend/xauusd_intraday_results.json')

# ── 1. Load data ──────────────────────────────────────────────────────────
t0 = time.time()
XAU_1M = Path('/Users/firdab/Desktop/flow-hub/data/hf_cache/XAUUSD_1m.csv')
df = pd.read_csv(XAU_1M)
df.columns = [c.strip('<>').lower() for c in df.columns]
df['datetime'] = pd.to_datetime(df['datetime'])
df = df.set_index('datetime').sort_index()
df = df[~df.index.duplicated(keep='first')]
df = df[['open', 'high', 'low', 'close', 'tickvol' if 'tickvol' in df.columns else 'volume']]
df = df.rename(columns={'tickvol': 'volume'}).dropna()

# Resample to 5-minute bars
df = df.resample('5min').agg({
    'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum'
}).dropna()
print(f"Loaded {df.shape[0]:,} 5-min bars: {df.index.min()} to {df.index.max()}")

# ── 2. Precompute indicators ──────────────────────────────────────────────
# HH/LL over rolling lookback windows (12=1h, 24=2h, 36=3h)
# We'll compute for max lookback = 36 bars (3 hours)
MAX_LOOKBACK = 36
df['hh_12'] = df['high'].rolling(12).max()
df['ll_12'] = df['low'].rolling(12).min()
df['hh_24'] = df['high'].rolling(24).max()
df['ll_24'] = df['low'].rolling(24).min()
df['hh_36'] = df['high'].rolling(36).max()
df['ll_36'] = df['low'].rolling(36).min()

# ATR(14) on 5-min bars
atr_period = 14
df['atr'] = df['high'].rolling(atr_period).max() - df['low'].rolling(atr_period).min()
# Better ATR: standard method
high_low = df['high'] - df['low']
high_close = (df['high'] - df['close'].shift(1)).abs()
low_close = (df['low'] - df['close'].shift(1)).abs()
tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
df['atr'] = tr.rolling(atr_period).mean()

# EMA200 for 1-hour context (~12 5-min bars)
df['ema20'] = df['close'].ewm(span=20, adjust=False).mean()

print(f"Indicators computed in {time.time()-t0:.1f}s")

# ── 3. Session definitions (EST / America/New_York) ──────────────────────
# London: 03:00-11:00 EST | NY: 08:00-17:00 EST | Overlap: 08:00-11:00 EST
# XAUUSD trades 24/5 but we only trade during these sessions
NO_OVERNIGHT_START = DTime(0, 0)   # After midnight = overnight risk
NO_OVERNIGHT_END = DTime(5, 0)    # Before 5am EST = overnight risk
WEEKEND = {5, 6}  # Saturday=5, Sunday=6

# Hard exit 15 min before session end
SESSION_BUFFER_MIN = 15

# Max trades per session
MAX_TRADES_PER_SESSION = 5

# Data is UTC-5 (EST) or UTC-4 (EDT). We'll use timezone-aware conversion.
df_tz = df.tz_localize('UTC').tz_convert('America/New_York') if df.index.tz is None else df.index.tz_convert('America/New_York')
def backtest_segment(bars: pd.DataFrame, cfg: dict, segment_name: str) -> dict:
    """Fast single-pass backtest with precomputed indicators."""
    lookback = cfg['lookback']
    atr_stop_mult = cfg['atr_stop_mult']
    r_mult = cfg['r_multiple']
    max_hold = int(cfg['max_hold_hours'] * 60 / 5)
    min_frac = cfg.get('min_frac', 0.3)
# ── 4. Helper functions ──────────────────────────────────────────────────
def should_trade_timestamp(ts: pd.Timestamp) -> bool:
    """Check if timestamp is valid for trading."""
    if ts.weekday() in WEEKEND:
        return False
    t = ts.time()
    if t >= NO_OVERNIGHT_START and t < NO_OVERNIGHT_END:
        return False
    london = DTime(3, 0) <= t < DTime(11, 0)
    ny = DTime(8, 0) <= t < DTime(17, 0)
    return london or ny

def get_session_end(ts: pd.Timestamp) -> pd.Timestamp:
    """Get the hard session end for a given timestamp."""
    t = ts.time()
    if DTime(8, 0) <= t < DTime(17, 0):
        return ts.replace(hour=17, minute=0, second=0, microsecond=0)
    return ts.replace(hour=17, minute=0, second=0, microsecond=0)

def _sim_close(position: dict, exit_price: float, reason: str, bar: pd.Series) -> dict:
    """Simulate closing a position and compute net PnL."""
    direction = position['direction']
    size = position['size']
    pv = DEFAULT_PROFILES['XAUUSD'].point_value
    
    if direction == 'long':
        pnl = (exit_price - position['entry_price']) * size * pv
    else:
        pnl = (position['entry_price'] - exit_price) * size * pv
    
    # Cost: spread + slippage round-trip
    cost_model = get_cost_model('XAUUSD')
    spread_slip = cost_model.total_points_per_side() * 2
    cost = spread_slip * size * pv
    
    return {
        'direction': direction,
        'entry': position['entry_price'],
        'exit': exit_price,
        'size': size,
        'pnl': pnl,
        'cost': cost,
        'net_pnl': pnl - cost,
        'reason': reason,
        'bars_held': position.get('bars_held', 0),
        'entry_ts': position.get('entry_ts'),
        'exit_ts': bar.name if isinstance(bar, pd.Series) else None
    }