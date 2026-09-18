#!/usr/bin/env python3
import argparse, asyncio, json, sys
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / 'backend'
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot
from app.services.backtest_engine import BacktestConfig, run_backtest
from app.services.smc_analysis import analyze_structure, analyze_liquidity, compute_bias, build_signal
from app.models.instrument_profile import load_instrument_profiles

DISCLAIMER = 'Forward-test harness - research only; not a profitability or live-trading approval.'
FORWARD_SPLIT_RATIO = 0.20

def count_signals(frame, sym, cfg):
    sigs = []
    h = frame.copy()
    mb = cfg.lookback_days * 24 * 4
    for i in range(mb, len(h)):
        ca = h.index[i]
        cd = h.iloc[i]
        c = _bc(sym, h.iloc[:i+1], ca, cd, cfg)
        if c:
            sigs.append({'symbol': sym, 'timestamp': ca.isoformat(),
                'signal_type': c.get('signal_type','unknown'),
                'entry': c.get('entry'), 'stop_loss': c.get('stop_loss'),
                'take_profit': c.get('take_profit'),
                'sweep_qualified': c.get('sweep_qualified',False),
                'sweep_side': c.get('sweep_side')})
    return sigs

def _bc(sym, h, ts, cd, cfg):
    try:
        s = analyze_structure(h)
        l = analyze_liquidity(h)
        b = compute_bias(s, l)
        sig = build_signal(sym, h, s, l, b, float(cd['close']), require_liquidity_sweep=False)
        if sig:
            sig['timestamp'] = ts
            sig['sweep_qualified'] = bool(l.get('recent_sweep', False))
            if l.get('last_candle_bullish_sweep'): sig['sweep_side']='bullish'
            elif l.get('last_candle_bearish_sweep'): sig['sweep_side']='bearish'
            else: sig['sweep_side'] = None
        return sig
    except: return None

def run_fwd(sym, frame, cfg):
    n = len(frame)
    si = int(n * (1 - FORWARD_SPLIT_RATIO))
    td = frame.iloc[:si]
    fd = frame.iloc[si:]
    tr = run_backtest({sym: td}, cfg)
    fr = run_backtest({sym: fd}, cfg)
    fs = count_signals(fd, sym, cfg)
    t = fr.get('trades',[])
    w = sum(1 for x in t if x.get('outcome')=='won')
    lo = sum(1 for x in t if x.get('outcome')=='lost')
    e = sum(1 for x in t if x.get('outcome')=='end_of_data')
    nt = sum(1 for x in t if x.get('outcome')=='not_triggered')
    npnl = sum(x.get('net_pnl_usd',0.0) for x in t)
    res = w+lo
    wr = (w/res*100) if res>0 else 0.0
    return {'symbol':sym,
        'methodology':'Last 20% treated as forward. No live data. Sample split robustness check.',
        'data_periods':{'training':{'start':str(td.index[0]),'end':str(td.index[-1]),'bars':len(td)},
            'forward':{'start':str(fd.index[0]),'end':str(fd.index[-1]),'bars':len(fd)}},
        'signals_generated':len(fs), 'signal_log':fs[:20],
        'trades':{'total':len(t),'won':w,'lost':lo,'end_of_data_closes':e,'not_triggered':nt,'resolved':res},
        'win_rate_percent':round(wr,2), 'net_pnl_usd':round(npnl,2),
        'avg_trade_pnl_usd':round(npnl/len(t),2) if t else 0.0,
        'training_backtest':{'net_pnl_usd':round(tr['summary']['net_pnl_usd'],2),
            'win_rate_percent':tr['summary']['win_rate_percent'],
            'total_trades':len(tr.get('trades',[]))},
        'alignment_note':'Sample split robustness check, not independent forward performance.'}

def main(argv=None):
    ap = argparse.ArgumentParser(description='Stage 5 Forward-Test Harness')
    ap.add_argument('--symbol', default=None, help='Symbol')
    ap.add_argument('--capital', type=float, default=10000.0)
    ap.add_argument('--output', default='reports/forward_test_simulation.json')
    args = ap.parse_args(argv)
    syms = [args.symbol.upper()] if args.symbol else ['BTCUSD','ETHUSD','XAUUSD']
    cfg = BacktestConfig(symbols=syms, initial_capital=args.capital, lookback_days=730, timeframe='1h')
    print(DISCLAIMER)
    print(f'Forward-test harness: simulating manual signal generation on {syms}')
    print(f'Initial capital: ${args.capital:,.2f}')
    print(f'Forward split: last {int(FORWARD_SPLIT_RATIO*100)}% of data\n')
    res = {}
    for sy in syms:
        print('===== {} ====='.format(sy))
        try: frame = asyncio.run(trading_bot.get_ohlc(sy, '1h'))
        except Exception as exc: print('ERROR: {}'.format(exc)); res[sy]={'error':str(exc)}; continue
        if frame is None or frame.empty: print('ERROR: no data'); res[sy]={'error':'no data'}; continue
        r = run_fwd(sy, frame, cfg)
        res[sy] = r
        print('  Training: {} to {} ({} bars)'.format(r['data_periods']['training']['start'], r['data_periods']['training']['end'], r['data_periods']['training']['bars']))
        print('  Forward:  {} to {} ({} bars)'.format(r['data_periods']['forward']['start'], r['data_periods']['forward']['end'], r['data_periods']['forward']['bars']))
        print('  Signals: {}, Trades: {} (won={}, lost={}, EOD={})'.format(
            r['signals_generated'], r['trades']['total'],
            r['trades']['won'], r['trades']['lost'], r['trades']['end_of_data_closes']))
        print('  Win rate: {:.1f}%, Net PnL: ${:,.2f}'.format(r['win_rate_percent'], r['net_pnl_usd']))
        print('  Training PnL: ${:,.2f}, WR: {:.1f}%'.format(
            r['training_backtest']['net_pnl_usd'], r['training_backtest']['win_rate_percent']))
        print()
    rp = {'disclaimer':DISCLAIMER, 'generated_at':datetime.now(timezone.utc).isoformat(),
        'symbols_evaluated':syms, 'initial_capital':args.capital,
        'forward_split_ratio':FORWARD_SPLIT_RATIO, 'results':res}
    op = PROJECT_ROOT / args.output
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(rp, indent=2, default=str)+'\n')
    print('Report saved to: {}'.format(op))
    return 0

if __name__=='__main__': raise SystemExit(main())
