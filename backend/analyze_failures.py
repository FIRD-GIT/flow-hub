import json
from pathlib import Path

print("=" * 70)
print("FORENSIC ANALYSIS: WHY EACH STRATEGY FAILED")
print("=" * 70)

strategies = {
    'ORB': 'reports/audit_artifacts/ssrn_orb_us30_v1/dev_metrics.json',
    'ATR Breakout': 'reports/audit_artifacts/ssrn_atr_breakout_us30_v1/dev_metrics.json',
    'VWAP': 'reports/audit_artifacts/ssrn_vwap_continuation_us30_v1/dev_metrics.json',
}

for name, path in strategies.items():
    try:
        with open(path) as f:
            d = json.load(f)
        n = d['n_trades']
        if n == 0:
            continue
        print(f"\n{'='*60}")
        print(f"  {name}")
        print(f"{'='*60}")
        print(f"  n_trades: {n}  |  won: {d['n_won']}  |  lost: {d['n_lost']}")
        print(f"  win_rate: {d['win_rate']:.2f}%")
        print(f"  gross_pnl: {d['gross_pnl']:.2f}")
        print(f"  total_fees: {d['total_fees']:.2f}")
        print(f"  spread_cost: {d['spread_cost']:.2f}")
        print(f"  slippage_cost: {d['slippage_cost']:.2f}")
        print(f"  net_pnl: {d['net_pnl']:.2f}")
        print(f"  profit_factor: {d['profit_factor']:.4f}")
        print(f"  expectancy: {d['expectancy']:.4f}")
        print(f"  max_drawdown_pct: {d['max_drawdown_pct']:.2f}%")
        print(f"  avg_holding_bars: {d['avg_holding_bars']:.2f}")
        print(f"  gross_per_trade: {d['gross_pnl']/n:.2f}")
        print(f"  fees_per_trade: {d['total_fees']/n:.2f}")
        print(f"  net_per_trade: {d['net_pnl']/n:.2f}")
        if abs(d['gross_pnl']) > 0:
            print(f"  fees_pct_gross: {d['total_fees']/abs(d['gross_pnl'])*100:.1f}%")
        print(f"  long_trades: {d.get('long_trades', 'N/A')}  short_trades: {d.get('short_trades', 'N/A')}")
    except Exception as e:
        print(f"\n{name}: ERROR - {e}")

# Multi-Speed Trend
print(f"\n{'='*60}")
print(f"  Multi-Speed Trend (from full_audit.json)")
print(f"{'='*60}")
with open('reports/audit_artifacts/multi_speed_trend_us30_1h_v1/full_audit.json') as f:
    d = json.load(f)
cd = d['cost_decomposition']
sc = d['sizing_comparison']
n = sc['volatility_adjusted']['total_trades']
print(f"  n_trades: {n}")
print(f"  gross_pnl: {cd['gross_pnl']:.2f}")
print(f"  total_cost: {cd['total_cost']:.2f}")
print(f"  net_pnl: {cd['net_pnl']:.2f}")
print(f"  cost_pct_gross: {cd['cost_as_pct_of_gross']:.1f}%")
print(f"  max_drawdown_pct: {sc['volatility_adjusted']['max_drawdown_pct']:.2f}%")
print(f"  final_equity: {sc['volatility_adjusted']['final_equity']:.2f}")
print(f"  avg_contract_size: {sc['volatility_adjusted']['avg_contract_size']:.2f}")
print(f"  spread_cost: {cd['spread_cost']:.2f}")
print(f"  slippage_cost: {cd['slippage_cost']:.2f}")
print(f"  commission_cost: {cd['commission_cost']:.2f}")
print(f"  fees_per_trade: {cd['avg_cost_per_trade']:.2f}")
print(f"  failure_reasons: {d['failure_reasons']}")

# Also check the cost model profiles used
print(f"\n{'='*60}")
print(f"COST MODEL COMPARISON")
print(f"{'='*60}")
from app.services.cost_model import DEFAULT_PROFILES
for sym in ['US30', 'US30_BROKER_REALISTIC', 'XAUUSD']:
    p = DEFAULT_PROFILES.get(sym)
    if p:
        print(f"  {sym}: spread={p.spread_points}, slippage={p.slippage_points}, "
              f"comm={p.commission_percent}%, overnight={p.overnight_financing_bps}bps, "
              f"point_value=${p.point_value}")

# Check the multi_speed_trend cost profile (was different)
print(f"\n  Note: Multi-Speed used spread=2.0, slippage=1.0, commission=0.02% (more expensive)")
print(f"  US30_BROKER_REALISTIC uses spread=1.0, slippage=0.3, commission=0% (corrected)")
