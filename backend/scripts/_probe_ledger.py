import sys
sys.path.insert(0, "/Users/firdab/Desktop/flow-hub/backend")
import collections
import pandas as pd
from app.services.backtest_engine import BacktestConfig, run_backtest
from app.services.strategy_data import prepare_data

idx = pd.date_range("2023-01-02 00:00", periods=300, freq="h", tz="UTC").tz_localize(None)
close = [100.0 + i * 0.5 + (0.3 if i % 2 else -0.3) for i in range(300)]
df = pd.DataFrame(
    {"open": [c - 0.1 for c in close], "high": [c + 0.4 for c in close],
     "low": [c - 0.4 for c in close], "close": close, "volume": [100.0] * 300},
    index=idx,
)
cfg = BacktestConfig(
    symbols=["TEST"], strategy="htf_trend", lookback_days=36500,
    fee_percent_per_side=0.02, slippage_percent_per_side=0.02, regime_tag=True,
    htf_ema_period=50, pullback_ema_period=20, atr_stop_mult=2.0,
    r_multiple=2.5, pullback_buffer=0.05,
)
res = run_backtest({"TEST": prepare_data(df, "htf_trend", cfg)}, cfg)
print("n trades", len(res["trades"]))
keysets = collections.Counter(tuple(sorted(t.keys())) for t in res["trades"])
for k, v in keysets.items():
    print(v, "x keys:", k)
