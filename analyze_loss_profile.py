import json, statistics, math
from pathlib import Path
from datetime import datetime

def _safe(v):
    if v is None:
        return 0.0
    try:
        f = float(v)
        return f if math.isfinite(f) else 0.0
    except (TypeError, ValueError):
        return 0.0

def loss_profile(path, label):
    p = Path(path)
    if not p.exists():
        print(f"-- {label}: file not found")
        return
    d = json.loads(p.read_text())
    trades = d.get('trades', []) or []
    summary = d.get('summary', {}) or {}
    sig_flow = d.get('signal_flow', {}) or {}
    data_ranges = d.get('actual_data_ranges', {}) or {}
    print(f"== {label} ==")
    print(f"  file: {p.name}")
    print(f"  data_ranges: {data_ranges}")
    print(f"  trades_completed: {len(trades)}")
    print(f"  summary.total_signals: {summary.get('total_signals')}")
    print(f"  signal_flow.accepted_setups: {sig_flow.get('accepted_setups')}")
    print(f"  signal_flow.triggered_trades: {sig_flow.get('triggered_trades')}")
    print(f"  signal_flow.skipped_open_position: {sig_flow.get('skipped_open_position')}")
    print(f"  net_pnl_usd: {summary.get('net_pnl_usd')}")
    print(f"  gross_pnl_usd: {summary.get('gross_pnl_usd')}")
    print(f"  total_fees_usd: {summary.get('total_fees_usd')}")
    print(f"  win_rate_percent: {summary.get('win_rate_percent')}")
    print(f"  max_drawdown_percent: {summary.get('maximum_drawdown_percent')}")
    print(f"  max_concurrent_risk_percent: {sig_flow.get('maximum_concurrent_risk_percent')}")
    print(f"  turnover_notional_usd: {sig_flow.get('turnover_notional_usd')}")
    print(f"  avg_holding_minutes: {sig_flow.get('average_holding_minutes')}")
    if not trades:
        print("  No completed trades; nothing to profile.")
        print()
        return
    gross = [_safe(t.get('gross_pnl_usd')) for t in trades]
    net   = [_safe(t.get('net_pnl_usd')) for t in trades]
    fees  = [_safe(t.get('total_fee', t.get('fees_usd'))) for t in trades]
    holding = []
    dist_tp = []
    dist_sl = []
    for t in trades:
        try:
            if t.get('entry_timestamp') and t.get('exit_timestamp'):
                et = datetime.fromisoformat(str(t['entry_timestamp']).replace('Z',''))
                xt = datetime.fromisoformat(str(t['exit_timestamp']).replace('Z',''))
                holding.append((xt - et).total_seconds() / 60.0)
        except Exception:
            pass
        try:
            if t.get('intended_entry') and t.get('take_profit') and t.get('direction'):
                if t['direction'] == 'long':
                    dist_tp.append(_safe(t['take_profit']) - _safe(t['intended_entry']))
                elif t['direction'] == 'short':
                    dist_tp.append(_safe(t['intended_entry']) - _safe(t['take_profit']))
            if t.get('intended_entry') and t.get('stop_loss') and t.get('direction'):
                if t['direction'] == 'long':
                    dist_sl.append(_safe(t['intended_entry']) - _safe(t['stop_loss']))
                elif t['direction'] == 'short':
                    dist_sl.append(_safe(t['stop_loss']) - _safe(t['intended_entry']))
        except Exception:
            pass
    print(f"  gross_pnl_usd per trade: min={min(gross):.2f} median={statistics.median(gross):.2f} mean={statistics.mean(gross):.2f} max={max(gross):.2f}")
    print(f"  net_pnl_usd per trade:   min={min(net):.2f} median={statistics.median(net):.2f} mean={statistics.mean(net):.2f} max={max(net):.2f}")
    fee_dominated = sum(1 for g, f in zip(gross, fees) if abs(g) < f)
    true_loss = sum(1 for g, n in zip(gross, net) if g < 0 and n < 0)
    winners = [g for g in gross if g > 0]
    losers = [abs(g) for g in gross if g < 0]
    w_avg = statistics.mean(winners) if winners else 0
    l_avg = statistics.mean(losers) if losers else 0
    print(f"  fee-dominated trades (|gross| < fee): {fee_dominated}/{len(trades)} ({fee_dominated/len(trades)*100:.1f}%)")
    print(f"  true directional losses (gross<0 & net<0): {true_loss}/{len(trades)} ({true_loss/len(trades)*100:.1f}%)")
    print(f"  winner/loser gross ratio: {w_avg/l_avg:.2f} (winner avg={w_avg:.2f}, loser avg={l_avg:.2f})")
    print(f"  avg holding minutes: {statistics.mean(holding):.1f}" if holding else "  avg holding minutes: N/A")
    print(f"  avg distance to TP: {statistics.mean(dist_tp):.4f}" if dist_tp else "  avg distance to TP: N/A")
    print(f"  avg distance to SL: {statistics.mean(dist_sl):.4f}" if dist_sl else "  avg distance to SL: N/A")
    print()

base = '/Users/firdab/Desktop/flow-hub/research/backtests'
loss_profile(f'{base}/xauusd_7d_20260907T092559Z.json', 'XAUUSD 7d')
loss_profile(f'{base}/eurusd_7d_20260907T092559Z.json', 'EURUSD 7d')
loss_profile(f'{base}/xauusd_30d_20260907T092315Z.json', 'XAUUSD 30d')
loss_profile(f'{base}/eurusd_30d_20260907T092317Z.json', 'EURUSD 30d')
