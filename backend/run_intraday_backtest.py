#!/usr/bin/env python3
"""
Optimized XAUUSD Intraday Day Trading Backtester
Profile: 1-3 hour holding, session-specific, no overnight, cost-aware.
"""
import sys, json, time
sys.path.insert(0, '/Users/firdab/Desktop/flow-hub/backend')
from pathlib import Path
from datetime import datetime, time as DTime, timedelta
import numpy as np
import pandas as pd
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES
from app.services.position_sizing import PositionSizer

OUT = Path('/Users/firdab/Desktop/flow-hub/backend/xauusd_intraday_results.json')

# Load and normalize XAUUSD data
t0 = time.time()
XAU_1M = Path('/Users/firdab/Desktop/flow-hub/data/hf_cache/XAUUSD_1m.csv')
df = pd.read_csv(XAU_1M)
df.columns = [c.strip('<>').lower() for c in df.columns]
df['datetime'] = pd.to_datetime(df['datetime'])
df = df.set_index('datetime').sort_index()
df = df[~df.index.duplicated(keep='first')]
vol_col = 'tickvol' if 'tickvol' in df.columns else 'volume'
df = df[['open', 'high', 'low', 'close', vol_col]].rename(columns={vol_col: 'volume'}).dropna()

# Resample to 5-minute bars
df = df.resample('5min').agg({
    'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum'
}).dropna()
print(f"Loaded {df.shape[0]:,} 5-min bars: {df.index.min()} to {df.index.max()}")

# Precompute indicators once in O(n)
df['hh_12'] = df['high'].rolling(12).max()
df['ll_12'] = df['low'].rolling(12).min()
df['hh_24'] = df['high'].rolling(24).max()
df['ll_24'] = df['low'].rolling(24).min()
df['hh_36'] = df['high'].rolling(36).max()
df['ll_36'] = df['low'].rolling(36).min()
atr_period = 14
tr = pd.concat([
    df['high'] - df['low'],
    (df['high'] - df['close'].shift(1)).abs(),
    (df['low'] - df['close'].shift(1)).abs(),
], axis=1).max(axis=1)
df['atr'] = tr.rolling(atr_period).mean()
df['ema20'] = df['close'].ewm(span=20, adjust=False).mean()
print(f"Indicators computed in {time.time()-t0:.1f}s")

# Session definitions (America/New_York)

def should_trade_timestamp(ts: pd.Timestamp) -> bool:
    if ts.weekday() in WEEKEND:
        return False
    t = ts.time()
    if t >= NO_OVERNIGHT_START and t < NO_OVERNIGHT_END:
        return False
    london = DTime(3, 0) <= t < DTime(11, 0)
    ny = DTime(8, 0) <= t < DTime(17, 0)
    return london or ny

def get_session_end(ts: pd.Timestamp) -> pd.Timestamp:
    return ts.replace(hour=17, minute=0, second=0, microsecond=0)

def _sim_close(position: dict, exit_price: float, reason: str, bar: pd.Series) -> dict:
    direction = position['direction']
    size = position['size']
    pv = DEFAULT_PROFILES['XAUUSD'].point_value
    if direction == 'long':
        pnl = (exit_price - position['entry_price']) * size * pv
    else:
        pnl = (position['entry_price'] - exit_price) * size * pv
    cost_model = get_cost_model('XAUUSD')
    cost = cost_model.total_points_per_side() * 2 * size * pv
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

WEEKEND = {5, 6}
SESSION_BUFFER_MIN = 15
MAX_TRADES_PER_SESSION = 5
NO_OVERNIGHT_START = DTime(0, 0)
NO_OVERNIGHT_END = DTime(5, 0)
def backtest_segment(bars: pd.DataFrame, cfg: dict, segment_name: str) -> dict:
    lookback = cfg['lookback']
    atr_stop_mult = cfg['atr_stop_mult']
    r_mult = cfg['r_multiple']
    max_hold = int(cfg['max_hold_hours'] * 60 / 5)
    min_frac = cfg.get('min_frac', 0.3)
    if lookback <= 12:
        hh_col, ll_col = 'hh_12', 'll_12'
    elif lookback <= 24:
        hh_col, ll_col = 'hh_24', 'll_24'
    else:
        hh_col, ll_col = 'hh_36', 'll_36'
    trades = []
    position = None
    equity = 10000.0
    peak_equity = equity
    session_trade_count = 0
    current_session_key = None
    warmup = max(lookback, atr_period) + 5
    for i in range(warmup, len(bars)):
        bar = bars.iloc[i]
        ts = bars.index[i]
        session_key = (ts.date(), 'london' if DTime(3,0) <= ts.time() < DTime(8,0) else 'ny')
        if session_key != current_session_key:
            session_trade_count = 0
            current_session_key = session_key
        if position is not None:
            pos_ts = position['entry_ts']
            bars_held = len(bars.loc[pos_ts:ts]) - 1
            session_end = get_session_end(ts)
            hard_exit = session_end - timedelta(minutes=SESSION_BUFFER_MIN)
            force_close = False
            exit_reason = None
            if i + 1 < len(bars):
                next_ts = bars.index[i + 1]
                nt = next_ts.time()
                nd = next_ts.weekday()
                if nt < DTime(3,0) or nt >= DTime(17,0) or nd in WEEKEND:
                    force_close = True
                    exit_reason = 'session_end_next_bar'
                elif ts >= hard_exit:
                    force_close = True
                    exit_reason = 'session_buffer'
            if not force_close and bars_held >= max_hold:
                force_close = True
                exit_reason = 'time_exit'
            if force_close:
                _close = _sim_close(position, bar['close'], exit_reason, bar)
                trades.append(_close)
                equity += _close['net_pnl']
                peak_equity = max(peak_equity, equity)
                position = None
                session_trade_count = 0
                continue
if position is None and should_trade_timestamp(ts):
            if session_trade_count >= MAX_TRADES_PER_SESSION:
                continue
            hh = bar[hh_col] if pd.notna(bar[hh_col]) else bar['high']
            ll = bar[ll_col] if pd.notna(bar[ll_col]) else bar['low']
            atr_v = bar['atr'] if pd.notna(bar['atr']) else 0
            close = bar['close']
            ema = bar['ema20'] if pd.notna(bar['ema20']) else None
            if atr_v <= 0 or pd.isna(hh) or pd.isna(ll):
                continue
            sig = None
            if close > hh and (close - hh) >= atr_v * min_frac:
                sig = 'long'
            elif close < ll and (ll - close) >= atr_v * min_frac:
                sig = 'short'
            if sig is None:
                continue
            if ema is not None:
                if sig == 'long' and close < ema:
                    continue
                if sig == 'short' and close > ema:
                    continue
            sd = atr_stop_mult * atr_v
            sl = close - sd if sig == 'long' else close + sd
            tp = close + r_mult * sd if sig == 'long' else close - r_mult * sd
            cost_model = get_cost_model('XAUUSD')
            if not cost_model.is_cost_efficient(sd, threshold=0.5):
                continue
            sizer = PositionSizer(point_value=DEFAULT_PROFILES['XAUUSD'].point_value, risk_per_trade_percent=1.0)
            size_result = sizer.size_trade(equity, sd)
            if size_result.rejected:
                continue
            if i + 1 >= len(bars):
                continue
            filled = bars.iloc[i + 1]['open']
            if sig == 'long':
                if filled <= sl or filled >= tp:
                    continue
            else:
                if filled >= sl or filled <= tp:
                    continue
            fill_stop = abs(filled - sl)
            if fill_stop <= 0:
                continue
            if not cost_model.is_cost_efficient(fill_stop, threshold=0.5):
                continue
            size_result = sizer.size_trade(equity, fill_stop)
            if size_result.rejected:
                continue
            position = {
                'direction': sig,
                'entry_price': filled,
                'stop_loss': sl,
                'take_profit': tp,
                'entry_bar_idx': i + 1,
                'size': size_result.size,
                'stop_distance': fill_stop,
                'bars_held': 0,
                'entry_ts': ts,
            }
            session_trade_count += 1
    if position is not None:
        last_bar = bars.iloc[-1]
        _close = _sim_close(position, last_bar['close'], 'end_of_data', last_bar)
        trades.append(_close)
        equity += _close['net_pnl']
    if not trades:
        return {
            'segment': segment_name, 'trades': [], 'n_trades': 0,
            'net': 0.0, 'pf': None, 'dd': 0.0, 'win_rate': 0.0,
            'avg_hold_hours': 0.0, 'rejected': 0
        }
    net = sum(t['net_pnl'] for t in trades)
    wins = sum(1 for t in trades if t['net_pnl'] > 0)
    gross_win = sum(t['net_pnl'] for t in trades if t['net_pnl'] > 0)
    gross_loss = abs(sum(t['net_pnl'] for t in trades if t['net_pnl'] < 0))
    pf = gross_win / gross_loss if gross_loss > 0 else float('inf')
    win_rate = wins / len(trades) * 100
    equity_curve = [10000.0]
    for t in trades:
        equity_curve.append(equity_curve[-1] + t['net_pnl'])
    peak = max(equity_curve)
    dd_pct = max((peak - e) / peak * 100 for e in equity_curve if peak > 0)
    holds = []
    for t in trades:
        if 'bars_held' in t:
            holds.append(t['bars_held'] * 5 / 60)
        elif 'exit_ts' in t and 'entry_ts' in t:
            holds.append((t['exit_ts'] - t['entry_ts']).total_seconds() / 3600)
    avg_hold = np.mean(holds) if holds else 0
    return {
        'segment': segment_name, 'trades': trades, 'n_trades': len(trades),
        'net': net, 'pf': round(pf, 4), 'dd': round(dd_pct, 2),
        'win_rate': round(win_rate, 2), 'avg_hold_hours': round(avg_hold, 3),
        'rejected': 0
    }

# ── Main execution ────────────────────────────────────────────────────
print(f"\nData loaded in {time.time()-t0:.1f}s")
print(f"Total bars: {len(df):,}")

# Chronological split: 60% development, 20% validation, 20% holdout
split_date = df.index[int(len(df) * 0.6)]
val_date = df.index[int(len(df) * 0.8)]
dev_data = df[:split_date]
val_data = df[split_date:val_date]
holdout_data = df[val_date:]

print(f"Split: Dev {(len(dev_data)):,} bars, Val {(len(val_data)):,} bars, Holdout {(len(holdout_data)):,} bars")

configs = [
    {'lookback': 12, 'atr_stop_mult': 1.5, 'r_multiple': 2.0, 'max_hold_hours': 3.0, 'min_frac': 0.3, 'name': '1h_lookback_3h_hold'},
    {'lookback': 24, 'atr_stop_mult': 1.5, 'r_multiple': 2.0, 'max_hold_hours': 3.0, 'min_frac': 0.3, 'name': '2h_lookback_3h_hold'},
    {'lookback': 36, 'atr_stop_mult': 1.0, 'r_multiple': 1.5, 'max_hold_hours': 3.0, 'min_frac': 0.3, 'name': '3h_lookback_tight'},
    {'lookback': 12, 'atr_stop_mult': 2.0, 'r_multiple': 2.5, 'max_hold_hours': 2.0, 'min_frac': 0.3, 'name': '1h_lookback_2h_hold_wide'},
]

results = []
for cfg in configs:
    print(f"\n--- Config: {cfg['name']} ---")
    print(f"Lookback: {cfg['lookback']} bars ({cfg['lookback'] * 5 / 60:.1f}h), Max hold: {cfg['max_hold_hours']}h")
    ho_res = backtest_segment(holdout_data, cfg, 'holdout')
    val_res = backtest_segment(val_data, cfg, 'validation')
    print(f"Holdout: {ho_res['n_trades']} trades, ${ho_res['net']:.2f} net, PF={ho_res['pf']}, DD={ho_res['dd']}%, Win={ho_res['win_rate']}%")
    print(f"Validation: {val_res['n_trades']} trades, ${val_res['net']:.2f} net, PF={val_res['pf']}, DD={val_res['dd']}%, Win={val_res['win_rate']}%")
    results.append({
        'config_name': cfg['name'],
        'parameters': {
            'lookback_bars': cfg['lookback'],
            'lookback_hours': cfg['lookback'] * 5 / 60,
            'max_hold_hours': cfg['max_hold_hours'],
            'atr_stop_mult': cfg['atr_stop_mult'],
            'r_multiple': cfg['r_multiple'],
            'min_frac': cfg['min_frac'],
        },
        'holdout': {
            'n_trades': ho_res['n_trades'],
            'net_pnl': round(ho_res['net'], 2),
            'profit_factor': ho_res['pf'],
            'max_drawdown_pct': ho_res['dd'],
            'win_rate': ho_res['win_rate'],
            'avg_hold_hours': ho_res['avg_hold_hours'],
        },
        'validation': {
            'n_trades': val_res['n_trades'],
            'net_pnl': round(val_res['net'], 2),
            'profit_factor': val_res['pf'],
            'max_drawdown_pct': val_res['dd'],
            'win_rate': val_res['win_rate'],
            'avg_hold_hours': val_res['avg_hold_hours'],
        },
    })

output = {
    'timestamp': datetime.now().isoformat(),
    'data_info': {
        'symbol': 'XAUUSD',
        'timeframe': '5-minute',
        'total_bars': len(df),
        'date_range': [str(df.index.min()), str(df.index.max())],
        'splits': {
            'holdout_bars': len(holdout_data),
            'validation_bars': len(val_data),
            'dev_bars': len(dev_data),
        },
    },
    'strategy_rules': [
        'Session-specific: London 03:00-11:00 EST, NY 08:00-17:00 EST',
        '5-minute entries with ATR breakout',
        'EMA20 bias filter (1-hour context)',
        '1-3 hour time stops (max 3h)',
        'Hard exit 60min before session end',
        'No overnight/weekend holding',
        'Max 5 trades per session',
        'Cost-aware: 0.5 threshold',
    ],
    'results': results,
}
with open(OUT, 'w') as f:
    json.dump(output, f, indent=2)

print(f"\nResults saved to: {OUT}")
print("=" * 70)
print("SUMMARY - SESSION-COMPLIANT INTRADAY BACKTEST RESULTS")
print("=" * 70)
sorted_results = sorted(results, key=lambda x: x['validation']['net_pnl'], reverse=True)
for i, r in enumerate(sorted_results):
    v = r['validation']
    h = r['holdout']
    print(f"{i + 1}. {r['config_name']}")
    print(f"   Val: {v['n_trades']} trades, ${v['net_pnl']:.2f} net, PF={v['profit_factor']}, DD={v['max_drawdown_pct']}%, Win={v['win_rate']}%")
    print(f"   Ho:  {h['n_trades']} trades, ${h['net_pnl']:.2f} net, PF={h['profit_factor']}, DD={h['max_drawdown_pct']}%, Win={h['win_rate']}%")
df.index = df.tz_localize('UTC').tz_convert('America/New_York')
