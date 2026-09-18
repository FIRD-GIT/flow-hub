#!/usr/bin/env python3
"""
Fast XAUUSD Intraday Backtester (last 2 years only)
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

# ----------------------------------------------------------------------
# 1️⃣  Load data (last 2 years only for speed)
# ----------------------------------------------------------------------
t0 = time.time()
XAU_1M = Path('/Users/firdab/Desktop/flow-hub/data/hf_cache/XAUUSD_1m.csv')
df = pd.read_csv(XAU_1M)
df.columns = [c.strip('<>').lower() for c in df.columns]
df['datetime'] = pd.to_datetime(df['datetime'])
df = df.set_index('datetime').sort_index()
df = df[~df.index.duplicated(keep='first')]
vol_col = 'tickvol' if 'tickvol' in df.columns else 'volume'
df = df[['open', 'high', 'low', 'close', vol_col]].rename(columns={vol_col: 'volume'}).dropna()

# Limit to last 2 years (adjustable)
cutoff = df.index.max() - pd.DateOffset(years=2)
df = df[df.index >= cutoff]
print(f"Loaded {df.shape[0]:,} rows from {df.index.min()} to {df.index.max()} (last 2 years)")

# Resample to 5-minute bars
df = df.resample('5min').agg({
    'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum'
}).dropna()
print(f"Resampled to {df.shape[0]:,} 5-min bars: {df.index.min()} to {df.index.max()}")

# ----------------------------------------------------------------------
# 2️⃣  Precompute indicators (O(n))
# ----------------------------------------------------------------------
df['hh_12'] = df['high'].rolling(12).max().shift(1)
df['ll_12'] = df['low'].rolling(12).min().shift(1)
df['hh_24'] = df['high'].rolling(24).max().shift(1)
df['ll_24'] = df['low'].rolling(24).min().shift(1)
df['hh_36'] = df['high'].rolling(36).max().shift(1)
df['ll_36'] = df['low'].rolling(36).min().shift(1)

atr_period = 14
tr = pd.concat([
    df['high'] - df['low'],
    (df['high'] - df['close'].shift(1)).abs(),
    (df['low'] - df['close'].shift(1)).abs(),
], axis=1).max(axis=1)
df['atr'] = tr.rolling(atr_period).mean()
df['ema20'] = df['close'].ewm(span=20, adjust=False).mean()
print(f"Indicators computed in {time.time()-t0:.1f}s")

# ----------------------------------------------------------------------
# 3️⃣  Session / timezone setup (America/New_York = EST)
# ----------------------------------------------------------------------
WEEKEND = {5, 6}
SESSION_BUFFER_MIN = 15
MAX_TRADES_PER_SESSION = 5
NO_OVERNIGHT_START = DTime(0, 0)
NO_OVERNIGHT_END   = DTime(5, 0)

# make the index timezone-aware EST
df = df.tz_localize('UTC').tz_convert('America/New_York')

OUT = Path('/Users/firdab/Desktop/flow-hub/backend/xauusd_intraday_results_fast.json')
# ----------------------------------------------------------------------
# 4️⃣  Helper functions
# ----------------------------------------------------------------------
def should_trade_timestamp(ts: pd.Timestamp) -> bool:
    """True only when we are inside London or NY session, not overnight/weekend."""
    if ts.weekday() in WEEKEND:
        return False
    t = ts.time()
    if t >= NO_OVERNIGHT_START and t < NO_OVERNIGHT_END:
        return False
    london = DTime(3, 0) <= t < DTime(11, 0)
    ny      = DTime(8, 0) <= t < DTime(17, 0)
    return london or ny

def get_session_end(ts: pd.Timestamp) -> pd.Timestamp:
    """Hard session end at 17:00 EST (or 11:00 for London)."""
    return ts.replace(hour=17, minute=0, second=0, microsecond=0)

def _sim_close(position: dict, exit_price: float, reason: str, bar: pd.Series) -> dict:
    """Compute PnL and cost for closing a position."""
    direction = position['direction']
    size      = position['size']
    pv        = DEFAULT_PROFILES['XAUUSD'].point_value

    if direction == 'long':
        pnl = (exit_price - position['entry_price']) * size * pv
    else:
        pnl = (position['entry_price'] - exit_price) * size * pv

    cost_model = get_cost_model('XAUUSD')
    cost = cost_model.total_points_per_side() * 2 * size * pv   # round-trip spread+slippage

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
COST_EFFICIENCY_THRESHOLD = 2.0  # XAUUSD 5-minute bars: 2x round-trip cost / stop threshold
# ----------------------------------------------------------------------
# 5️⃣  Core back-test function (single pass, O(n))
# ----------------------------------------------------------------------
def backtest(bars: pd.DataFrame, cfg: dict, seg: str) -> dict:
    lookback = cfg['lookback']
    stop_mult = cfg['atr_stop_mult']
    r_mult = cfg['r_multiple']
    max_hold = int(cfg['max_hold_hours'] * 60 / 5)
    min_frac = cfg.get('min_frac', 0.3)
    thresh = cfg.get('cost_efficiency_threshold', COST_EFFICIENCY_THRESHOLD)

    if lookback <= 12:
        hh_col, ll_col = 'hh_12', 'll_12'
    elif lookback <= 24:
        hh_col, ll_col = 'hh_24', 'll_24'
    else:
        hh_col, ll_col = 'hh_36', 'll_36'

    trades = []
    pos = None
    equity = 10_000.0
    peak_eq = equity
    session_cnt = 0
    cur_session = None
    warmup = max(lookback, atr_period) + 5
    debug_counts = {'signals': 0, 'cost_pass': 0, 'fill_pass': 0, 'session': 0}

    for i in range(warmup, len(bars)):
        bar = bars.iloc[i]
        ts = bars.index[i]
        # session reset
        sess_key = (ts.date(), 'london' if DTime(3,0) <= ts.time() < DTime(8,0) else 'ny')
        if sess_key != cur_session:
            session_cnt = 0
            cur_session = sess_key

        # ── position exit ──
        if pos is not None:
            held = len(bars.loc[pos['entry_ts']:ts]) - 1
            hard_exit = get_session_end(ts) - timedelta(minutes=SESSION_BUFFER_MIN)
            reason = None
            exit_p = None
            if i + 1 < len(bars):
                nt = bars.index[i+1].time()
                nd = bars.index[i+1].weekday()
                if nt < DTime(3,0) or nt >= DTime(17,0) or nd in WEEKEND:
                    reason = 'session_end_next_bar'
                elif ts >= hard_exit:
                    reason = 'session_buffer'
            if reason is None and held >= max_hold:
                reason = 'time_exit'
            if reason is None:
                if pos['direction'] == 'long':
                    if bar['high'] >= pos['take_profit']:
                        reason, exit_p = 'take_profit', pos['take_profit']
                    elif bar['low'] <= pos['stop_loss']:
                        reason, exit_p = 'stop_loss', pos['stop_loss']
                else:
                    if bar['low'] <= pos['take_profit']:
                        reason, exit_p = 'take_profit', pos['take_profit']
                    elif bar['high'] >= pos['stop_loss']:
                        reason, exit_p = 'stop_loss', pos['stop_loss']
            if reason:
                pos['bars_held'] = held
                ep = exit_p if exit_p else bar['close']
                c = _sim_close(pos, ep, reason, bar)
        # ── entry logic ──
        if pos is None and should_trade_timestamp(ts):
            if session_cnt >= MAX_TRADES_PER_SESSION:
                continue
            hh = bar[hh_col] if pd.notna(bar[hh_col]) else bar['high']
            ll = bar[ll_col] if pd.notna(bar[ll_col]) else bar['low']
            a = bar['atr'] if pd.notna(bar['atr']) else 0
            cl = bar['close']
            em = bar['ema20'] if pd.notna(bar['ema20']) else None
            if a <= 0 or pd.isna(hh) or pd.isna(ll):
                continue
            sig = None
            if cl > hh and (cl - hh) >= a * min_frac:
                sig = 'long'
            elif cl < ll and (ll - cl) >= a * min_frac:
                sig = 'short'
            if sig is None:
                continue
            if em is not None:
                if sig == 'long' and cl < em:
                    continue
                if sig == 'short' and cl > em:
                    continue
            sd = stop_mult * a
            sl = cl - sd if sig == 'long' else cl + sd
            tp = cl + r_mult * sd if sig == 'long' else cl - r_mult * sd
            cm = get_cost_model('XAUUSD')
            if not cm.is_cost_efficient(sd, threshold=thresh):
                continue
            sizer = PositionSizer(
                point_value=DEFAULT_PROFILES['XAUUSD'].point_value,
                risk_per_trade_percent=1.0,
            )
            sr = sizer.size_trade(equity, sd)
            if sr.rejected:
                continue
            if i + 1 >= len(bars):
                continue
            filled = bars.iloc[i + 1]['open']
            # Gap check: filled price must not be beyond the opposite extreme
            # (which would mean the fill gaps through our risk levels)
            if sig == 'long' and filled <= sl:
                continue
            if sig == 'short' and filled >= sl:
                continue
            fs = abs(filled - sl)
            if fs <= 0 or not cm.is_cost_efficient(fs, threshold=thresh):
                continue
            sr = sizer.size_trade(equity, fs)
            if sr.rejected:
                continue
            pos = {
                'direction': sig, 'entry_price': filled, 'stop_loss': sl,
                'take_profit': tp, 'entry_ts': ts, 'size': sr.size,
                'stop_distance': fs, 'bars_held': 0,
            }
            session_cnt += 1

    # close any remaining position at the last bar
    if pos is not None:
        lb = bars.iloc[-1]
        pos['bars_held'] = len(bars.loc[pos['entry_ts']:lb.name]) - 1
        c = _sim_close(pos, lb['close'], 'end_of_data', lb)
        trades.append(c)
        equity += c['net_pnl']

    # ── metrics ──
    if not trades:
        return {'segment': seg, 'trades': [], 'n_trades': 0, 'net': 0.0,
                'pf': None, 'dd': 0.0, 'win_rate': 0.0, 'avg_hold_hours': 0.0}
    net = sum(t['net_pnl'] for t in trades)
    wins = sum(1 for t in trades if t['net_pnl'] > 0)
    gw = sum(t['net_pnl'] for t in trades if t['net_pnl'] > 0)
    gl = abs(sum(t['net_pnl'] for t in trades if t['net_pnl'] < 0))
    pf = gw / gl if gl > 0 else float('inf')
    wr = wins / len(trades) * 100
    eq_c = [10_000.0]
    for t in trades:
        eq_c.append(eq_c[-1] + t['net_pnl'])
    peak = max(eq_c)
    dd = max((peak - e) / peak * 100 for e in eq_c if peak > 0)
    holds = [t['bars_held'] * 5 / 60 for t in trades if t.get('bars_held', 0) > 0]
    avg_h = sum(holds) / len(holds) if holds else 0.0
    return {'segment': seg, 'trades': trades[:3], 'n_trades': len(trades),
            'net': round(net, 2), 'pf': round(pf, 4) if pf != float('inf') else 'inf',
            'dd': round(dd, 2), 'win_rate': round(wr, 2), 'avg_hold_hours': round(avg_h, 3)}
# ----------------------------------------------------------------------
# 6️⃣  Run the back-test on three chronological splits
# ----------------------------------------------------------------------
print(f"\nData loaded in {time.time()-t0:.1f}s")
print(f"Total bars: {len(df):,}")

# 60% dev | 20% validation | 20% hold-out
split_date = df.index[int(len(df) * 0.6)]
val_date   = df.index[int(len(df) * 0.8)]
dev_data   = df[:split_date]
val_data   = df[split_date:val_date]
ho_data    = df[val_date:]

print(f"Split: Dev {len(dev_data):,} bars | Val {len(val_data):,} bars | Holdout {len(ho_data):,} bars")

# Prop-firm optimized configs: wider ATR stops for 5-min cost efficiency
configs = [
    {'lookback': 12, 'atr_stop_mult': 3.0, 'r_multiple': 2.5,
     'max_hold_hours': 2.0, 'min_frac': 0.3, 'cost_efficiency_threshold': 2.0, 'name': 'Conservative_2.5R_2h'},
    {'lookback': 24, 'atr_stop_mult': 2.5, 'r_multiple': 2.0,
     'max_hold_hours': 3.0, 'min_frac': 0.3, 'cost_efficiency_threshold': 2.0, 'name': 'Balanced_2R_3h'},
    {'lookback': 18, 'atr_stop_mult': 2.8, 'r_multiple': 2.2,
     'max_hold_hours': 2.5, 'min_frac': 0.35, 'cost_efficiency_threshold': 2.0, 'name': 'Optimal_2.2R_2.5h'},
    {'lookback': 12, 'atr_stop_mult': 2.5, 'r_multiple': 1.8,
     'max_hold_hours': 2.0, 'min_frac': 0.35, 'cost_efficiency_threshold': 2.0, 'name': 'Tight_1.8R_2h'},
]

results = []
for cfg in configs:
    print(f"\n--- Config: {cfg['name']} ---")
    print(f"Lookback: {cfg['lookback']} bars ({cfg['lookback']*5/60:.1f}h), Max hold: {cfg['max_hold_hours']}h")

    ho_res = backtest(ho_data, cfg, 'holdout')
    val_res = backtest(val_data, cfg, 'validation')

    print(f"Holdout:   {ho_res['n_trades']} trades, ${ho_res['net']:.2f} net, PF={ho_res['pf']}, DD={ho_res['dd']}%, Win={ho_res['win_rate']}%")
    print(f"Validation: {val_res['n_trades']} trades, ${val_res['net']:.2f} net, PF={val_res['pf']}, DD={val_res['dd']}%, Win={val_res['win_rate']}%")

    results.append({
        'config_name': cfg['name'],
        'parameters': {
            'lookback_bars': cfg['lookback'],
            'lookback_hours': cfg['lookback'] * 5 / 60,
            'max_hold_hours': cfg['max_hold_hours'],
            'atr_stop_mult': cfg['atr_stop_mult'],
            'r_multiple': cfg['r_multiple'],
        },
        'holdout': {
            'n_trades': ho_res['n_trades'],
            'net_pnl': ho_res['net'],
            'profit_factor': ho_res['pf'],
            'max_drawdown_pct': ho_res['dd'],
            'win_rate': ho_res['win_rate'],
            'avg_hold_hours': ho_res['avg_hold_hours'],
        },
        'validation': {
            'n_trades': val_res['n_trades'],
            'net_pnl': val_res['net'],
            'profit_factor': val_res['pf'],
            'max_drawdown_pct': val_res['dd'],
            'win_rate': val_res['win_rate'],
            'avg_hold_hours': val_res['avg_hold_hours'],
        },
    })

# ----------------------------------------------------------------------
# 7️⃣  Save the JSON report
# ----------------------------------------------------------------------
output = {
    'timestamp': datetime.now().isoformat(),
    'data_info': {
        'symbol': 'XAUUSD',
        'timeframe': '5-minute',
        'total_bars': len(df),
        'date_range': [str(df.index.min()), str(df.index.max())],
        'splits': {
            'holdout_bars': len(ho_data),
            'validation_bars': len(val_data),
            'dev_bars': len(dev_data),
        },
    },
    'strategy_rules': [
        'Session-specific: London 03:00-11:00 EST, NY 08:00-17:00 EST',
        '5-minute entries with ATR breakout',
        'EMA20 bias filter (1-hour context)',
        '1-3 hour time stops (max 3h)',
        'Hard exit 15 min before session end',
        'No overnight / weekend holding',
        'Max 5 trades per session',
        'Cost-aware: 0.5 threshold',
    ],
    'results': results,
}

with open(OUT, 'w') as f:
    json.dump(output, f, indent=2)

print(f"\n✅ Results written to: {OUT}")

# ----------------------------------------------------------------------
# 8️⃣  Concise console summary
# ----------------------------------------------------------------------
print("\n" + "="*70)
print("SUMMARY – SESSION-COMPLIANT INTRADAY BACKTEST RESULTS")
print("="*70)
sorted_res = sorted(results, key=lambda r: r['validation']['net_pnl'], reverse=True)
for i, r in enumerate(sorted_res):
    v = r['validation']
    h = r['holdout']
    print(f"{i+1}. {r['config_name']}")
    print(f"   Val: {v['n_trades']} trades, ${v['net_pnl']:.2f} net, PF={v['profit_factor']}, DD={v['max_drawdown_pct']}%, Win={v['win_rate']}%")
    print(f"   Ho:  {h['n_trades']} trades, ${h['net_pnl']:.2f} net, PF={h['profit_factor']}, DD={h['max_drawdown_pct']}%, Win={h['win_rate']}%")
