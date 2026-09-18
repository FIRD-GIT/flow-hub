#!/usr/bin/env python3
"""Smoke test for strategy modules + engine integration."""
import sys
sys.path.insert(0, '.')

import pandas as pd
from app.services.strategy_data import prepare_data
from app.services.strategy_families import (
    generate_htf_trend_signal, generate_orb_signal,
    generate_vol_momentum_signal, generate_mr_regime_signal,
)
from app.services.backtest_engine import BacktestConfig, run_backtest

# --- US30 1h ---
df = pd.read_csv('../data/dukascopy/US30_1h.csv', index_col=0, parse_dates=True)
for c in df.columns:
    df[c] = pd.to_numeric(df[c], errors='coerce')
df = df.dropna()
print(f'US30: {len(df)} bars, {df.index[0]} -> {df.index[-1]}')

strategies = ['htf_trend', 'orb', 'vol_momentum', 'mr_regime']
for strat in strategies:
    cfg = BacktestConfig(symbols=['US30'], strategy=strat, lookback_days=36500,
                         atr_stop_mult=2.0, r_multiple=2.5)
    prep = prepare_data(df, strat, cfg)
    extras = [c for c in prep.columns if c not in ('open', 'high', 'low', 'close', 'volume')]
    print(f'  {strat}: extra cols = {extras}')

    # Run a short backtest on last 2000 bars.
    data = {'US30': df.tail(2000)}
    cfg2 = BacktestConfig(symbols=['US30'], strategy=strat, lookback_days=36500,
                          atr_stop_mult=2.0, r_multiple=2.5, regime_tag=True)
    result = run_backtest(data, cfg2)
    print(f'    -> trades={result["trade_count"]}, net_pnl={result["net_pnl_usd"]:.2f}, pf={result["profit_factor"]}')

print('\nAll smoke tests passed.')
