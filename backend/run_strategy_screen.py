#!/usr/bin/env python3
"""Screen all strategies across symbols to find forward-test candidates."""

import subprocess
import json
import sys
import os
from pathlib import Path

os.chdir('/Users/firdab/Desktop/flow-hub')

strategies = ['atr_breakout', 'htf_trend', 'multi_speed_trend', 'orb', 'regime_mean_rev', 'vol_momentum', 'vwap_continuation']
symbol_configs = {
    'US30': ('1h', 'US30'),
    'XAUUSD': ('5m', 'XAUUSD'),
}
config_path = 'backend/configs/atr_breakout_5m.json'

results = []
for symbol, (timeframe, cost_profile) in symbol_configs.items():
    for strategy in strategies:
        cmd = [
            sys.executable, 'backend/backtest_cli.py',
            '--config', config_path,
            '--strategy', strategy,
            '--symbol', symbol,
            '--timeframe', timeframe,
            '--cost-scenario', 'base',
            '--rows', '15000',
        ]
        print(f'Running: {strategy} on {symbol} ({timeframe})...', flush=True)
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if result.returncode == 0:
                report = None
                for line in result.stdout.split('\n'):
                    if 'Results saved to' in line:
                        report = line.split('Results saved to')[-1].strip()
                        break
                if report and Path(report).exists():
                    data = json.loads(Path(report).read_text())
                    dev = data['results'].get('dev', {})
                    val = data['results'].get('val', {})
                    ho = data['results'].get('holdout', {})
                    entry = {
                        'strategy': strategy,
                        'symbol': symbol,
                        'timeframe': timeframe,
                        'cost_profile': cost_profile,
                        'dev_trades': dev.get('n_trades', 0),
                        'dev_pnl': round(dev.get('net_pnl', 0), 2),
                        'dev_wr': dev.get('win_rate', 0),
                        'dev_pf': dev.get('profit_factor'),
                        'dev_dd': dev.get('max_drawdown_pct'),
                        'dev_rejected_cost': dev.get('rejected_by_cost', 0),
                        'val_trades': val.get('n_trades', 0),
                        'val_pnl': round(val.get('net_pnl', 0), 2),
                        'val_wr': val.get('win_rate', 0),
                        'val_pf': val.get('profit_factor'),
                        'val_dd': val.get('max_drawdown_pct'),
                        'holdout_trades': ho.get('n_trades', 0),
                        'holdout_pnl': round(ho.get('net_pnl', 0), 2),
                        'holdout_wr': ho.get('win_rate', 0),
                        'holdout_pf': ho.get('profit_factor'),
                        'holdout_dd': ho.get('max_drawdown_pct'),
                        'report': report,
                    }
                    results.append(entry)
                    print(f"  OK {strategy} {symbol}: dev={dev.get('n_trades',0)}T ({dev.get('win_rate',0):.1f}% WR, ${dev.get('net_pnl',0):,.2f}) val={val.get('n_trades',0)}T (${val.get('net_pnl',0):,.2f}) ho={ho.get('n_trades',0)}T (${ho.get('net_pnl',0):,.2f})", flush=True)
                else:
                    results.append({'strategy': strategy, 'symbol': symbol, 'error': 'no report'})
                    print(f'  FAIL {strategy} {symbol}: no report generated', flush=True)
            else:
                err = result.stderr[:200] if result.stderr else result.stdout[:200]
                results.append({'strategy': strategy, 'symbol': symbol, 'error': err})
                print(f'  FAIL {strategy} {symbol}: FAILED - {err}', flush=True)
        except subprocess.TimeoutExpired:
            results.append({'strategy': strategy, 'symbol': symbol, 'error': 'timeout'})
            print(f'  FAIL {strategy} {symbol}: TIMEOUT', flush=True)
        except Exception as e:
            results.append({'strategy': strategy, 'symbol': symbol, 'error': str(e)[:200]})
            print(f'  FAIL {strategy} {symbol}: EXCEPTION - {e}', flush=True)

print('=== SUMMARY ===')
print(f"{'Strategy':20} {'Symbol':8} {'DevT':>5} {'DevWR':>6} {'DevPNL':>10} {'ValT':>5} {'ValPNL':>10} {'HoT':>5} {'HoPNL':>10}")
for r in results:
    if 'error' not in r:
        print(f"{r['strategy']:20} {r['symbol']:8} {r['dev_trades']:5} {r['dev_wr']:6.1f}% {r['dev_pnl']:10,.2f} {r['val_trades']:5} {r['val_pnl']:10,.2f} {r['holdout_trades']:5} {r['holdout_pnl']:10,.2f}")
    else:
        print(f"{r['strategy']:20} {r['symbol']:8} ERROR: {r['error'][:80]}")

Path('backend/reports').mkdir(exist_ok=True)
with open('backend/reports/strategy_screen_results.json', 'w') as f:
    json.dump(results, f, indent=2)
print('Saved to backend/reports/strategy_screen_results.json')
