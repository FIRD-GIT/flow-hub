import sys
sys.path.insert(0, '.')
from pathlib import Path
from app.services.research_strategies import generate_atr_breakout_signal
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import split_chronological
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES
from app.services.position_sizing import PositionSizer
import pandas as pd

XAU_1M = Path('/Users/firdab/Desktop/flow-hub/data/hf_cache/XAUUSD_1m.csv')
df = pd.read_csv(XAU_1M)
rename = {c: c.strip("<>").lower() for c in df.columns}
df = df.rename(columns=rename)
dt_col = "datetime" if "datetime" in df.columns else df.columns[0]
df[dt_col] = pd.to_datetime(df[dt_col])
df = df.set_index(dt_col)
df.index.name = "datetime"
if "tickvol" in df.columns:
    df = df.rename(columns={"tickvol": "volume"})
keep = [c for c in ["open", "high", "low", "close", "volume"] if c in df.columns]
df = df[keep].sort_index()
df = df[~df.index.duplicated(keep="first")]
df = df.resample("1h").agg({
    "open": "first", "high": "max", "low": "min",
    "close": "last", "volume": "sum"
}).dropna()

# Test a few configs for XAUUSD
combos = [
    (40, 0.3, 2.0, 2.5, 0),
    (60, 0.5, 2.5, 3.0, 50),
    (80, 0.5, 3.0, 3.0, 50),
]

class Cfg:
    def __init__(self, lb, bf, sm, rm, mh=50):
        self.lookback = lb
        self.atr_period = 14
        self.breakout_atr_fraction = bf
        self.atr_stop_mult = sm
        self.r_multiple = rm
        self.time_exit_bars = mh
        self.exit_mode = "fixed_r"

sr = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)

for i, combo in enumerate(combos):
    cfg = Cfg(*combo)
    print(f'\\n=== XAUUSD Config {i+1}: {combo} ===')
    
    # Holdout
    holdout_data = sr.holdout
    res_ho = run_strategy_backtest(
        holdout_data, generate_atr_breakout_signal, cfg, "XAUUSD",
        initial_equity=10000, cost_model=get_cost_model("XAUUSD"),
        sizer=PositionSizer(point_value=DEFAULT_PROFILES["XAUUSD"].point_value,
                            risk_per_trade_percent=1.0),
        cost_efficiency_threshold=0.5, segment_name="holdout")
    
    m_ho = {'n_trades': len(res_ho.trades), 'net': res_ho.net_pnl, 'pf': res_ho.profit_factor, 'dd': res_ho.max_drawdown_pct}
    print(f'HOLDOUT: net=${m_ho["net"]} trades={m_ho["n_trades"]} pf={m_ho["pf"]} dd={m_ho["dd"]}% win={res_ho.win_rate}%')
    
    # Validation
    val_data = sr.validation
    res_val = run_strategy_backtest(
        val_data, generate_atr_breakout_signal, cfg, "XAUUSD",
        initial_equity=10000, cost_model=get_cost_model("XAUUSD"),
        sizer=PositionSizer(point_value=DEFAULT_PROFILES["XAUUSD"].point_value,
                            risk_per_trade_percent=1.0),
        cost_efficiency_threshold=0.5, segment_name="val")
    
    m_val = {'n_trades': len(res_val.trades), 'net': res_val.net_pnl, 'pf': res_val.profit_factor, 'dd': res_val.max_drawdown_pct}
    print(f'VALID:  net=${m_val["net"]} trades={m_val["n_trades"]} pf={m_val["pf"]} dd={m_val["dd"]}% win={res_val.win_rate}%')