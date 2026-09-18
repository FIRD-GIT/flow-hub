
"""
Daily/Weekly Monitoring Script for ATR Breakout Strategy
Run this to track performance degradation over time.
Usage: python3 monitor.py
"""
import sys
sys.path.insert(0, '.')
from pathlib import Path
import pandas as pd
import json
from datetime import datetime
from app.services.research_strategies import generate_atr_breakout_signal
from app.services.research_runner import run_strategy_backtest
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES
from app.services.position_sizing import PositionSizer

# Best config from validation
class Cfg:
    def __init__(self, lb, bf, sm, rm, mh=50):
        self.lookback = lb
        self.atr_period = 14
        self.breakout_atr_fraction = bf
        self.atr_stop_mult = sm
        self.r_multiple = rm
        self.time_exit_bars = mh
        self.exit_mode = "fixed_r"

MONITOR_CONFIG = Cfg(40, 0.3, 2.0, 2.5, 0)

US30 = Path('/Users/firdab/Desktop/flow-hub/data/dukascopy/US30_1h.csv')

def run_monitoring():
    """Run monitoring on latest data and save results."""
    
    df = pd.read_csv(US30, parse_dates=[0], index_col=0)
    df = df.sort_index().drop_duplicates(keep='first').rename(columns=str.lower)
    df = df[['open', 'high', 'low', 'close', 'volume']]
    
    # Use recent 30% as "current period" for monitoring
    cutoff_idx = int(len(df) * 0.7)
    cutoff = df.index[cutoff_idx]
    recent = df[df.index >= cutoff]
    
    if len(recent) < 100:
        print("ERROR: Not enough data for monitoring")
        return
    
    cost_model = get_cost_model("US30")
    sizer = PositionSizer(
        point_value=DEFAULT_PROFILES["US30"].point_value,
        risk_per_trade_percent=1.0
    )
    
    res = run_strategy_backtest(
        recent, generate_atr_breakout_signal, MONITOR_CONFIG, "US30",
        initial_equity=10000, cost_model=cost_model,
        sizer=sizer, cost_efficiency_threshold=0.5
    )
    
    result = {
        "timestamp": datetime.now().isoformat(),
        "config": [40, 0.3, 2.0, 2.5, 0],
        "n_trades": len(res.trades),
        "net_pnl": res.net_pnl,
        "profit_factor": res.profit_factor,
        "max_drawdown_pct": res.max_drawdown_pct,
        "win_rate": res.win_rate
    }
    
    # Save to monitoring log
    log_file = Path('/Users/firdab/Desktop/flow-hub/backend/monitoring_log.json')
    if log_file.exists():
        with open(log_file) as f:
            logs = json.load(f)
    else:
        logs = []
    
    logs.append(result)
    with open(log_file, 'w') as f:
        json.dump(logs, f, indent=2)
    
    print(f"Monitoring result: net=${result['net_pnl']:.0f}, PF={result['profit_factor']:.2f}")
    return result

if __name__ == "__main__":
    run_monitoring()
