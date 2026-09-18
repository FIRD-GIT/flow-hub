import sys
sys.path.insert(0, '.')
from pathlib import Path
from app.services.research_strategies import generate_atr_breakout_signal
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import split_chronological
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES
from app.services.position_sizing import PositionSizer
import pandas as pd

US30 = Path('/Users/firdab/Desktop/flow-hub/data/dukascopy/US30_1h.csv')
df = pd.read_csv(US30, parse_dates=[0], index_col=0)
df = df.sort_index().drop_duplicates(keep='first').rename(columns=str.lower)
df = df[['open', 'high', 'low', 'close', 'volume']]

best_params = (80, 0.5, 3.0, 3.0, 50)

class Cfg:
    def __init__(self, lb, bf, sm, rm, mh=50):
        self.lookback = lb
        self.atr_period = 14
        self.breakout_atr_fraction = bf
        self.atr_stop_mult = sm
        self.r_multiple = rm
        self.time_exit_bars = mh
        self.exit_mode = "fixed_r"

cfg = Cfg(*best_params)

sr = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)

# Holdout validation
holdout_data = sr.holdout
res_ho = run_strategy_backtest(
    holdout_data, generate_atr_breakout_signal, cfg, "US30",
    initial_equity=10000, cost_model=get_cost_model("US30"),
    sizer=PositionSizer(point_value=DEFAULT_PROFILES["US30"].point_value,
                        risk_per_trade_percent=1.0),
    cost_efficiency_threshold=0.5, segment_name="holdout")

print(f'=== HOLDOUT VALIDATION ===')
print(f'Config: {best_params}')
print(f'Final equity: {res_ho.final_equity}')
print(f'Net PnL: {res_ho.net_pnl}')
print(f'Total trades: {len(res_ho.trades)}')
print(f'Win rate: {res_ho.win_rate}%')
print(f'Profit factor: {res_ho.profit_factor}')
print(f'Max drawdown: {res_ho.max_drawdown_pct}%')

# Validation  
val_data = sr.validation
res_val = run_strategy_backtest(
    val_data, generate_atr_breakout_signal, cfg, "US30",
    initial_equity=10000, cost_model=get_cost_model("US30"),
    sizer=PositionSizer(point_value=DEFAULT_PROFILES["US30"].point_value,
                        risk_per_trade_percent=1.0),
    cost_efficiency_threshold=0.5, segment_name="val")

print(f'\\n=== VALIDATION ===')
print(f'Config: {best_params}')
print(f'Final equity: {res_val.final_equity}')
print(f'Net PnL: {res_val.net_pnl}')
print(f'Total trades: {len(res_val.trades)}')
print(f'Win rate: {res_val.win_rate}%')
print(f'Profit factor: {res_val.profit_factor}')
print(f'Max drawdown: {res_val.max_drawdown_pct}%')