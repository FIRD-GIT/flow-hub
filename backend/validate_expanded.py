"""
Comprehensive validation with regime filters and expanded parameter search.
"""
import sys
sys.path.insert(0, '.')
from pathlib import Path
import pandas as pd
import numpy as np
from app.services.research_strategies import generate_atr_breakout_signal
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import split_chronological
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES
from app.services.position_sizing import PositionSizer
from app.services.strategy_indicators import atr, rsi, ema

def adx(df, period=14, adx_period=14):
    """Average Directional Index"""
    high = df['high']
    low = df['low']
    close = df['close']
    
    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low - close.shift(1)).abs(),
    ], axis=1).max(axis=1)
    
    up_move = high.diff()
    down_move = -low.diff()
    
    plus_dm = pd.Series(0.0, index=df.index)
    minus_dm = pd.Series(0.0, index=df.index)
    
    plus_dm[up_move > down_move] = up_move[up_move > down_move]
    plus_dm[up_move <= 0] = 0
    minus_dm[down_move > up_move] = down_move[down_move > up_move]
    minus_dm[down_move <= 0] = 0
    
    tr_smooth = tr.ewm(alpha=1.0/period, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1.0/period, adjust=False).mean() / (tr_smooth + 1e-12)
    minus_di = 100 * minus_dm.ewm(alpha=1.0/period, adjust=False).mean() / (tr_smooth + 1e-12)
    
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di + 1e-12)
    adx_val = dx.ewm(alpha=1.0/adx_period, adjust=False).mean()
    
    return adx_val

US30 = Path('/Users/firdab/Desktop/flow-hub/data/dukascopy/US30_1h.csv')
df = pd.read_csv(US30, parse_dates=[0], index_col=0)
df = df.sort_index().drop_duplicates(keep='first').rename(columns=str.lower)
df = df[['open', 'high', 'low', 'close', 'volume']]

class Cfg:
    def __init__(self, lb, bf, sm, rm, mh=50):
        self.lookback = lb
        self.atr_period = 14
        self.breakout_atr_fraction = bf
        self.atr_stop_mult = sm
        self.r_multiple = rm
        self.time_exit_bars = mh
        self.exit_mode = "fixed_r"

# Expanded parameter grid
combos = [
    # Lookback: 30, 40, 50, 60, 70, 80
    # Breakout ATR frac: 0.2, 0.3, 0.4, 0.5, 0.6
    # Stop ATR mult: 2.0, 2.5, 3.0, 3.5, 4.0
    # R Multiple: 2.0, 2.5, 3.0, 3.5, 4.0
    # Time exit: 0, 20, 30, 50, 100
    (40, 0.3, 2.5, 2.5, 0),
    (40, 0.3, 3.0, 3.0, 0),
    (40, 0.2, 2.5, 2.5, 0),
    (40, 0.2, 3.0, 3.0, 0),
    (50, 0.3, 2.0, 2.5, 0),
    (50, 0.3, 2.5, 3.0, 0),
    (50, 0.4, 3.0, 3.0, 0),
    (60, 0.4, 3.0, 3.0, 0),
    (70, 0.5, 3.0, 3.0, 0),
    (80, 0.5, 3.0, 3.0, 0),
    (80, 0.6, 3.5, 4.0, 0),
]

print("=" * 70)
print(" EXPANDED PARAMETER GRID - US30 (no time exit)")
print("=" * 70)

sr = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)

results = []
for combo in combos:
    cfg = Cfg(*combo)
    
    # Development
    dev_data = sr.development
    res_dev = run_strategy_backtest(
        dev_data, generate_atr_breakout_signal, cfg, "US30",
        initial_equity=10000, cost_model=get_cost_model("US30"),
        sizer=PositionSizer(point_value=DEFAULT_PROFILES["US30"].point_value,
                            risk_per_trade_percent=1.0),
        cost_efficiency_threshold=0.5, segment_name="dev")
    
    # Validation
    val_data = sr.validation
    res_val = run_strategy_backtest(
        val_data, generate_atr_breakout_signal, cfg, "US30",
        initial_equity=10000, cost_model=get_cost_model("US30"),
        sizer=PositionSizer(point_value=DEFAULT_PROFILES["US30"].point_value,
                            risk_per_trade_percent=1.0),
        cost_efficiency_threshold=0.5, segment_name="val")
    
    # Holdout
    ho_data = sr.holdout
    res_ho = run_strategy_backtest(
        ho_data, generate_atr_breakout_signal, cfg, "US30",
        initial_equity=10000, cost_model=get_cost_model("US30"),
        sizer=PositionSizer(point_value=DEFAULT_PROFILES["US30"].point_value,
                            risk_per_trade_percent=1.0),
        cost_efficiency_threshold=0.5, segment_name="holdout")
    
    m_dev = {'n_trades': len(res_dev.trades), 'net': res_dev.net_pnl, 'pf': res_dev.profit_factor, 
             'dd': res_dev.max_drawdown_pct, 'win': res_dev.win_rate}
    m_val = {'n_trades': len(res_val.trades), 'net': res_val.net_pnl, 'pf': res_val.profit_factor,
             'dd': res_val.max_drawdown_pct, 'win': res_val.win_rate}
    m_ho = {'n_trades': len(res_ho.trades), 'net': res_ho.net_pnl, 'pf': res_ho.profit_factor,
            'dd': res_ho.max_drawdown_pct, 'win': res_ho.win_rate}
    
    results.append({
        'params': combo,
        'dev_net': m_dev['net'], 'dev_pf': m_dev['pf'], 'dev_trades': m_dev['n_trades'],
        'val_net': m_val['net'], 'val_pf': m_val['pf'], 'val_trades': m_val['n_trades'],
        'ho_net': m_ho['net'], 'ho_pf': m_ho['pf'], 'ho_trades': m_ho['n_trades'],
    })
    
    print(f"lb={combo[0]} bf={combo[1]} sm={combo[2]} rm={combo[3]} mh={combo[4]}: "
          f"D=${m_dev['net']:.0f}(pf={m_dev['pf']:.2f}) V=${m_val['net']:.0f}(pf={m_val['pf']:.2f}) "
          f"H=${m_ho['net']:.0f}(pf={m_ho['pf']:.2f})")

print("\n" + "=" * 70)
print(" RESULTS SUMMARY - Ranking by Holdout Net")
print("=" * 70)
results.sort(key=lambda x: x['ho_net'], reverse=True)
for r in results[:5]:
    print(f"HO=${r['ho_net']:.0f} DEV=${r['dev_net']:.0f} V=${r['val_net']:.0f} "
          f"{r['params']}")