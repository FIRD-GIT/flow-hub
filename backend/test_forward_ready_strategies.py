#!/usr/bin/env python3
"""Forward-ready strategy test for XAUUSD."""
import sys, json, time
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
import numpy as np
sys.path.insert(0, "/Users/firdab/Desktop/flow-hub/backend")
from app.services.cost_model import get_cost_model
from app.services.position_sizing import PositionSizer
from app.services.research_strategies import (
    generate_atr_breakout_signal, generate_multi_speed_trend_signal,
    generate_regime_mean_rev_signal, generate_orb_signal,
    generate_vwap_continuation_signal,
)
from app.services.data_splitter import split_chronological
HISTORY_WINDOW = 1000
def load_data():
    # Try the hf_cache location first, then raw
    hf_path = Path('/Users/firdab/Desktop/flow-hub/data/hf_cache/XAUUSD_1m.csv')
    raw_path = Path('/Users/firdab/Desktop/flow-hub/backend/data/raw/XAUUSD_1m_full.csv')
    
    csv_path = hf_path if hf_path.exists() else raw_path
    if not csv_path.exists():
        raise FileNotFoundError(f"Data not found at {csv_path}")
    
    print('Loading data ...', flush=True)
    t0 = time.time()
    df = pd.read_csv(csv_path, parse_dates=['datetime'], index_col='datetime')
    df = df.rename(columns={'<open>': 'open', '<high>': 'high', '<low>': 'low',
                            '<close>': 'close', '<tickvol>': 'volume'})
    print(f'Loaded {len(df):,} bars in {time.time()-t0:.1f}s', flush=True)
    def resample(base, minutes):
        rule = f'{minutes}min'
        return base.resample(rule).agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum'}).dropna()
    df_5m = resample(df, 5)
    df_15m = resample(df, 15)
    df_30m = resample(df, 30)
    df_60m = resample(df, 60)
    tr_5m = pd.concat([df_5m['high'] - df_5m['low'], (df_5m['high'] - df_5m['close'].shift(1)).abs(), (df_5m['low'] - df_5m['close'].shift(1)).abs()], axis=1).max(axis=1)
    df_5m['atr'] = tr_5m.rolling(14).mean()
    print(f'Data shapes: 1m={len(df):,} 5m={len(df_5m):,} 15m={len(df_15m):,} 30m={len(df_30m):,} 60m={len(df_60m):,}', flush=True)
    return df, df_5m, df_15m, df_30m, df_60m
def make_config(overrides=None):
    class Cfg:
        def __init__(self):
            self.atr_period=14; self.atr_stop_mult=2.0; self.r_multiple=2.0
            self.history_window=HISTORY_WINDOW; self.time_exit_bars=0
            self.same_candle_tp_sl_rule='lost'; self.cost_efficiency_threshold=0.5
            self.trend_filter=True; self.trend_ema_period=50; self.trend_lookback=20
            self.trend_momentum_period=10; self.trend_chop_threshold=0.3
            self.lookback=20; self.breakout_atr_fraction=0.5; self.signal_mode='ema_cross'
            self.htf_ema_period=80; self.stf_fast_ema=20; self.stf_slow_ema=40
            self.mean_period=20; self.rsi_period=14; self.rsi_oversold=30.0
            self.rsi_overbought=70.0; self.chop_threshold=0.3; self.mr_target_mult=1.5
            self.vol_exclusion_pct=90; self.vol_lookback=100
            self.session_start_utc='08:00'; self.session_end_utc='17:00'
            self.vol_filter='none'; self.vol_low_pct=25; self.vol_high_pct=75
            self.orb_minutes=30; self.entry_mode='close_above'; self.direction='both'
            self.vwap_session_start_utc='08:00'; self.vwap_atr_fraction=0.5
            self.chop_max_crosses=5; self.chop_lookback=20
            self.session_open_hour=13; self.session_close_hour=22; self.mode='gap_direction'
            for k,v in (overrides or {}).items(): setattr(self,k,v)
    return Cfg()

def _check_entry_fill(signal, bar):
    entry = signal['entry']; direction = signal['signal_type']
    if direction == 'long': return float(bar['open']) if bar['low'] <= entry else None
    else: return float(bar['open']) if bar['high'] >= entry else None

def _check_exit(position, bar, bar_index, config):
    direction = position['direction']; sl = position['stop_loss']; tp = position['take_profit']
    time_exit = int(getattr(config, 'time_exit_bars', 0))
    if time_exit > 0 and (bar_index - position['entry_bar_index']) >= time_exit:
        return float(bar['close']), 'time_exit'
    if direction == 'long': sl_t = bar['low'] <= sl; tp_t = bar['high'] >= tp
    else: sl_t = bar['high'] >= sl; tp_t = bar['low'] <= tp
    if sl_t and tp_t:
        rule = getattr(config, 'same_candle_tp_sl_rule', 'lost')
        return (sl, 'sl') if rule == 'lost' else (tp, 'tp')
    elif sl_t: return sl, 'sl'
    elif tp_t: return tp, 'tp'
    return 0.0, None
def _close_position(position, exit_price, reason, cost_model, exit_timestamp):
    """Close using RAW prices + explicit costs (no double-counting)."""
    direction = position['direction']
    entry_price = position['entry_price']
    size = position['size']
    pv = cost_model.profile.point_value
    if direction == 'long':
        gross_pnl_points = exit_price - entry_price
    else:
        gross_pnl_points = entry_price - exit_price
    spread_cost = cost_model.spread_points_per_side() * size * pv * 2.0
    slippage_cost = cost_model.slippage_points_per_side() * size * pv * 2.0
    commission_cost = cost_model.commission_round_trip(entry_price, size)
    total_cost = spread_cost + slippage_cost + commission_cost
    gross_pnl = gross_pnl_points * size * pv
    net_pnl = gross_pnl - total_cost
    return {
        'direction': direction, 'entry_price': entry_price, 'exit_price': exit_price,
        'signal_timestamp': position.get('signal_timestamp'),
        'entry_timestamp': position['entry_timestamp'], 'exit_timestamp': exit_timestamp,
        'exit_reason': reason, 'size': size,
        'stop_loss': position.get('stop_loss'), 'take_profit': position.get('take_profit'),
        'stop_distance': position.get('stop_distance'), 'atr_value': position.get('atr_value'),
        'point_value': pv, 'equity_at_entry': position.get('equity_at_entry'),
        'intended_risk_usd': position.get('intended_risk_usd'),
        'actual_risk_usd': position.get('actual_risk_usd'),
        'risk_pct_of_equity': position.get('risk_pct_of_equity'),
        'commission_cost': round(commission_cost, 6),
        'r_multiple': (net_pnl / position['actual_risk_usd']) if position.get('actual_risk_usd') else None,
        'gross_pnl_usd': round(gross_pnl, 6), 'net_pnl_usd': round(net_pnl, 6),
        'spread_cost': round(spread_cost, 6), 'slippage_cost': round(slippage_cost, 6),
        'total_cost': round(total_cost, 6),
        'outcome': 'won' if net_pnl > 0 else 'lost'}

def _compute_result(trades, initial_equity, final_equity, max_dd_pct,
                    rejected_cost, segment_name, rejected_gap_stop=0,
                    rejected_gap_target=0):
    if not trades:
        return {'segment': segment_name, 'trades': [],
                'initial_equity': initial_equity, 'final_equity': final_equity,
                'gross_pnl': 0.0, 'net_pnl': 0.0, 'total_fees': 0.0,
                'spread_cost': 0.0, 'slippage_cost': 0.0, 'commission_cost': 0.0,
                'financing_cost': 0.0, 'n_trades': 0, 'n_won': 0, 'n_lost': 0,
                'win_rate': 0.0, 'profit_factor': None, 'expectancy': 0.0,
                'max_drawdown_pct': 0.0, 'avg_holding_bars': 0.0,
                'long_trades': 0, 'short_trades': 0,
                'rejected_by_cost': rejected_cost,
                'rejected_by_gap_stop': rejected_gap_stop,
                'rejected_by_gap_target': rejected_gap_target,
                'insufficient_data': False}
    net_pnl = sum(t['net_pnl_usd'] for t in trades)
    won = [t for t in trades if t['net_pnl_usd'] > 0]
    lost = [t for t in trades if t['net_pnl_usd'] <= 0]
    n_resolved = len(won) + len(lost)
    gross_profit = sum(t['net_pnl_usd'] for t in won)
    gross_loss = abs(sum(t['net_pnl_usd'] for t in lost))
    spread = sum(t.get('spread_cost', 0.0) for t in trades)
    slip = sum(t.get('slippage_cost', 0.0) for t in trades)
    commission = sum(t.get('commission_cost', 0.0) for t in trades)
    holding = []
    for t in trades:
        sig = t.get('signal_timestamp'); ext = t.get('exit_timestamp')
        if sig and ext:
            try: holding.append((ext - sig).total_seconds() / 3600.0)
            except (TypeError, AttributeError): pass
    avg_h = sum(holding) / len(holding) if holding else 0.0
    return {
        'segment': segment_name, 'trades': trades,
        'initial_equity': initial_equity, 'final_equity': final_equity,
        'gross_pnl': round(sum(t['gross_pnl_usd'] for t in trades), 2),
        'net_pnl': round(net_pnl, 2),
        'total_fees': round(spread + slip + commission, 2),
        'spread_cost': round(spread, 2), 'slippage_cost': round(slip, 2),
        'commission_cost': round(commission, 2), 'financing_cost': 0.0,
        'n_trades': len(trades), 'n_won': len(won), 'n_lost': len(lost),
        'win_rate': round(len(won) / n_resolved * 100.0, 2) if n_resolved else 0.0,
        'profit_factor': round(gross_profit / gross_loss, 4) if gross_loss > 0 else None,
        'expectancy': round(net_pnl / len(trades), 2),
        'max_drawdown_pct': round(max_dd_pct, 2), 'avg_holding_bars': round(avg_h, 2),
        'long_trades': len([t for t in trades if t['direction'] == 'long']),
        'short_trades': len([t for t in trades if t['direction'] == 'short']),
        'rejected_by_cost': rejected_cost,
        'rejected_by_gap_stop': rejected_gap_stop,
        'rejected_by_gap_target': rejected_gap_target,
    }
def run_bounded_backtest(df, strategy_fn, config, cost_model, position_sizer, symbol):
    """Run one strategy on one segment with bounded history windows."""
    initial_equity = 10000.0
    equity = initial_equity
    peak_equity = equity
    max_dd_pct = 0.0
    trades = []
    rejected_cost = 0
    rejected_gap_stop = 0
    rejected_gap_target = 0
    position = None
    warmup = int(getattr(config, 'warmup_bars', 50))
    history_window = int(getattr(config, 'history_window', HISTORY_WINDOW))
    if len(df) < warmup + 2:
        return _compute_result([], initial_equity, equity, max_dd_pct,
                               rejected_cost, 'bounded', rejected_gap_stop,
                               rejected_gap_target)

    for i in range(warmup, len(df)):
        current_bar = df.iloc[i]
        timestamp = df.index[i]
        if position is not None:
            exit_price, exit_reason = _check_exit(position, current_bar, i, config)
            if exit_reason is not None:
                trade = _close_position(position, exit_price, exit_reason,
                                        cost_model, timestamp)
                trades.append(trade)
                equity += trade['net_pnl_usd']
                peak_equity = max(peak_equity, equity)
                drawdown = (peak_equity - equity) / peak_equity * 100.0
                max_dd_pct = max(max_dd_pct, drawdown)
                position = None

        if position is None:
            start = max(warmup, i - history_window)
            history = df.iloc[start:i]
            signal = strategy_fn(symbol, history, timestamp, config)
            if signal is None:
                continue
            entry_price = float(signal['entry'])
            stop_loss = float(signal['stop_loss'])
            take_profit = float(signal['take_profit'])
            direction = signal['signal_type']
            stop_distance = abs(entry_price - stop_loss)
            if not cost_model.is_cost_efficient(
                    stop_distance,
                    threshold=float(getattr(config, 'cost_efficiency_threshold', 0.5))):
                rejected_cost += 1
                continue
            size_result = position_sizer.size_trade(equity, stop_distance)
            if size_result.rejected:
                continue
            if i + 1 >= len(df):
                continue
            next_bar = df.iloc[i + 1]
            filled = _check_entry_fill(signal, next_bar)
            if filled is None:
                continue
            if direction == 'long':
                if filled <= stop_loss:
                    rejected_gap_stop += 1
                    continue
                if filled >= take_profit:
                    rejected_gap_target += 1
                    continue
            else:
                if filled >= stop_loss:
                    rejected_gap_stop += 1
                    continue
                if filled <= take_profit:
                    rejected_gap_target += 1
                    continue
            fill_stop_distance = abs(filled - stop_loss)
            if fill_stop_distance <= 0:
                rejected_gap_stop += 1
                continue
            if not cost_model.is_cost_efficient(
                    fill_stop_distance,
                    threshold=float(getattr(config, 'cost_efficiency_threshold', 0.5))):
                rejected_cost += 1
                continue
            size_result = position_sizer.size_trade(equity, fill_stop_distance)
            if size_result.rejected:
                continue
            intended_risk = equity * position_sizer.risk_per_trade_percent / 100.0
            actual_risk = (size_result.size * fill_stop_distance
                           * cost_model.profile.point_value)
            position = {
                'direction': direction,
                'entry_price': filled,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'entry_bar_index': i + 1,
                'size': size_result.size,
                'signal_timestamp': timestamp,
                'entry_timestamp': df.index[i + 1],
                'stop_distance': fill_stop_distance,
                'atr_value': float(signal.get('atr_value', 0.0)),
                'equity_at_entry': equity,
                'point_value': cost_model.profile.point_value,
                'intended_risk_usd': intended_risk,
                'actual_risk_usd': actual_risk,
                'risk_pct_of_equity': (actual_risk / equity * 100.0)
                                      if equity > 0 else 0.0,
            }

    if position is not None:
        last_bar = df.iloc[-1]
        trade = _close_position(position, float(last_bar['close']),
                                'end_of_data', cost_model, df.index[-1])
        trades.append(trade)
        equity += trade['net_pnl_usd']
        peak_equity = max(peak_equity, equity)
        drawdown = (peak_equity - equity) / peak_equity * 100.0
        max_dd_pct = max(max_dd_pct, drawdown)

    return _compute_result(trades, initial_equity, equity, max_dd_pct,
                           rejected_cost, 'bounded', rejected_gap_stop,
                           rejected_gap_target)
def check_forward_test_ready(dev_result, val_result, holdout_result):
    """Apply forward-readiness gates across dev/validation/holdout."""
    gates = []
    for segment, result in [('dev', dev_result), ('val', val_result), ('holdout', holdout_result)]:
        n = result.get('n_trades', 0)
        win = result.get('win_rate', 0.0)
        dd = result.get('max_drawdown_pct', 0.0)
        exp = result.get('expectancy', 0.0)
        gates.append({'segment': segment, 'n_trades': n, 'win_rate': win,
                      'max_drawdown_pct': dd, 'expectancy': exp,
                      'passed': n >= 10 and win >= 45.0 and dd <= 25.0 and exp > 0})
    return {'ready': all(g['passed'] for g in gates), 'gates': gates}

def test_strategy_on_timeframe(strategy_name, strategy_fn, timeframe, df, cost_model, position_sizer):
    """Test one strategy on one timeframe with chronological splits."""
    from app.services.research_runner import run_strategy_backtest
    print(f'  ... splitting {timeframe} ({len(df):,} bars)', flush=True)
    splits = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)
    dev = splits.development
    val = splits.validation
    holdout = splits.holdout
    config = make_config()
    t0 = time.time()
    dev_result = run_strategy_backtest(dev, strategy_fn, config, strategy_name,
        initial_equity=10000.0, cost_model=cost_model, sizer=position_sizer,
        cost_efficiency_threshold=float(getattr(config, 'cost_efficiency_threshold', 0.5)),
        segment_name='dev')
    print(f'  ... dev done: {dev_result.n_trades} trades in {time.time()-t0:.1f}s', flush=True)
    t0 = time.time()
    val_result = run_strategy_backtest(val, strategy_fn, config, strategy_name,
        initial_equity=10000.0, cost_model=cost_model, sizer=position_sizer,
        cost_efficiency_threshold=float(getattr(config, 'cost_efficiency_threshold', 0.5)),
        segment_name='val')
    print(f'  ... val done: {val_result.n_trades} trades in {time.time()-t0:.1f}s', flush=True)
    t0 = time.time()
    holdout_result = run_strategy_backtest(holdout, strategy_fn, config, strategy_name,
        initial_equity=10000.0, cost_model=cost_model, sizer=position_sizer,
        cost_efficiency_threshold=float(getattr(config, 'cost_efficiency_threshold', 0.5)),
        segment_name='holdout')
    print(f'  ... holdout done: {holdout_result.n_trades} trades in {time.time()-t0:.1f}s', flush=True)
    def _d(r):
        return {'segment': r.segment, 'trades': r.trades,
                'initial_equity': r.initial_equity, 'final_equity': r.final_equity,
                'gross_pnl': r.gross_pnl, 'net_pnl': r.net_pnl, 'total_fees': r.total_fees,
                'spread_cost': r.spread_cost, 'slippage_cost': r.slippage_cost,
                'commission_cost': r.commission_cost, 'financing_cost': r.financing_cost,
                'n_trades': r.n_trades, 'n_won': r.n_won, 'n_lost': r.n_lost,
                'win_rate': round(r.win_rate, 2), 'profit_factor': r.profit_factor,
                'expectancy': round(r.net_pnl / r.n_trades, 2) if r.n_trades else 0.0,
                'max_drawdown_pct': round(r.max_drawdown_pct, 2),
                'avg_holding_bars': r.avg_holding_bars,
                'long_trades': r.long_trades, 'short_trades': r.short_trades,
                'rejected_by_cost': r.rejected_by_cost,
                'rejected_by_gap_stop': r.rejected_by_gap_stop,
                'rejected_by_gap_target': r.rejected_by_gap_target,
                'insufficient_data': r.insufficient_data}
    dev_d, val_d, ho_d = _d(dev_result), _d(val_result), _d(holdout_result)
    readiness = check_forward_test_ready(dev_d, val_d, ho_d)
    return {'strategy': strategy_name, 'timeframe': timeframe,
            'dev': dev_d, 'val': val_d, 'holdout': ho_d,
            'readiness': readiness}

def run_comprehensive_test(df_5m, df_15m, df_30m, df_60m):
    """Run the full 5 x 4 matrix."""
    cost_model = get_cost_model('XAUUSD_BROKER_REALISTIC')
    position_sizer = PositionSizer(point_value=cost_model.profile.point_value)
    strategies = [
        ('atr_breakout', generate_atr_breakout_signal),
        ('multi_speed_trend', generate_multi_speed_trend_signal),
        ('regime_mean_rev', generate_regime_mean_rev_signal),
        ('orb', generate_orb_signal),
        ('vwap_continuation', generate_vwap_continuation_signal),
    ]
    dataframes = {'5m': df_5m, '15m': df_15m, '30m': df_30m, '60m': df_60m}
    results = []
    total = len(strategies) * len(dataframes)
    done = 0
    for strategy_name, strategy_fn in strategies:
        for timeframe, df in dataframes.items():
            done += 1
            print(f'[{done}/{total}] {strategy_name} @ {timeframe}', flush=True)
            try:
                result = test_strategy_on_timeframe(strategy_name, strategy_fn, timeframe, df, cost_model, position_sizer)
                results.append(result)
            except Exception as exc:
                print(f'ERROR {strategy_name} @ {timeframe}: {exc}', flush=True)
                results.append({'strategy': strategy_name, 'timeframe': timeframe, 'error': str(exc)})
    return results

def main():
    output_path = Path('/Users/firdab/Desktop/flow-hub/backend/forward_test_analysis_results.json')
    started = time.time()
    print('Starting comprehensive forward-ready strategy test ...', flush=True)
    df, df_5m, df_15m, df_30m, df_60m = load_data()
    results = run_comprehensive_test(df_5m, df_15m, df_30m, df_60m)
    elapsed = time.time() - started
    output = {'generated_at': datetime.now(timezone.utc).isoformat(),
              'elapsed_seconds': round(elapsed, 2),
              'history_window': HISTORY_WINDOW,
              'results': results}
    output_path.write_text(json.dumps(output, indent=2, default=str))
    print(f'Done in {elapsed:.1f}s. Wrote {output_path}', flush=True)

if __name__ == '__main__':
    main()

