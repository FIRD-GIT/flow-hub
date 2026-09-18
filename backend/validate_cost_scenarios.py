"""
Cost scenario analysis for ATR Breakout strategy.
Tests the strategy under different cost assumptions.
"""
import sys
sys.path.insert(0, '.')
from pathlib import Path
import pandas as pd
import numpy as np
from app.services.research_strategies import generate_atr_breakout_signal
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import split_chronological
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES, InstrumentCostProfile
from app.services.position_sizing import PositionSizer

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

# Cost scenarios: base, stress_25 (+10%), stress_50 (+25%), severe (+50%)
scenarios = [
    ("base", 1.0),
    ("stress_25", 1.10),
    ("stress_50", 1.25),
    ("severe", 1.50),
]

# Test the most promising configs
configs = [
    (40, 0.2, 2.5, 2.5, 0),   # Best holdout performer
    (40, 0.2, 3.0, 3.0, 0),   # Second best holdout
    (50, 0.3, 2.0, 2.5, 0),   # Dev-friendly config
]

print("=" * 70)
print("COST SCENARIO ANALYSIS - ATR BREAKOUT")
print("=" * 70)

sr = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)

for combo in configs:
    cfg = Cfg(*combo)
    print(f"\n--- Config {combo} ---")
    
    for scenario_name, multiplier in scenarios:
        # Create custom cost profile with stress multiplier
        base_profile = DEFAULT_PROFILES["US30"]
        stressed_profile = InstrumentCostProfile(
            symbol="US30",
            spread_points=base_profile.spread_points * multiplier,
            commission_per_lot=base_profile.commission_per_lot,
            commission_percent=base_profile.commission_percent,
            slippage_points=base_profile.slippage_points * multiplier,
            overnight_financing_bps=base_profile.overnight_financing_bps * multiplier,
            point_value=base_profile.point_value,
            lot_size=base_profile.lot_size,
        )
        
        cost_model = get_cost_model("US30", profile_override=stressed_profile)
        
        # Holdout
        ho_data = sr.holdout
        res_ho = run_strategy_backtest(
            ho_data, generate_atr_breakout_signal, cfg, "US30",
            initial_equity=10000, cost_model=cost_model,
            sizer=PositionSizer(point_value=base_profile.point_value,
                                risk_per_trade_percent=1.0),
            cost_efficiency_threshold=0.5, segment_name="holdout")
        
        m_ho = {'n_trades': len(res_ho.trades), 'net': res_ho.net_pnl, 'pf': res_ho.profit_factor, 'dd': res_ho.max_drawdown_pct}
        
        # Validation
        val_data = sr.validation
        res_val = run_strategy_backtest(
            val_data, generate_atr_breakout_signal, cfg, "US30",
            initial_equity=10000, cost_model=cost_model,
            sizer=PositionSizer(point_value=base_profile.point_value,
                                risk_per_trade_percent=1.0),
            cost_efficiency_threshold=0.5, segment_name="val")
        
        m_val = {'n_trades': len(res_val.trades), 'net': res_val.net_pnl, 'pf': res_val.profit_factor, 'dd': res_val.max_drawdown_pct}
        
        print(f"  {scenario_name:10s} (x{multiplier:.2f}): HO net=${m_ho['net']:.0f} (PF={m_ho['pf']:.2f}) | VAL net=${m_val['net']:.0f} (PF={m_val['pf']:.2f})")