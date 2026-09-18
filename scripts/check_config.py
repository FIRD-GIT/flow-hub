#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.services import backtest_engine
from app.services.backtest_engine import BacktestConfig, run_backtest
from tests.test_backtest_engine import BASE, frame, patch_candidates, rows
from datetime import timedelta

class MP:
    def __init__(self): self._undo = []
    def setattr(self, obj, name, val):
        old = getattr(obj, name, None)
        self._undo.append((obj, name, old))
        setattr(obj, name, val)
    def undo(self):
        for obj, name, old in reversed(self._undo):
            setattr(obj, name, old)

mp = MP()
# Signal at bar 50 so regime lookback (40 bars) has enough history.
signal_at = BASE + timedelta(minutes=15 * 50)
patch_candidates(mp, {"BTCUSD": {signal_at: "long"}})
data = rows(80)
data[52] = {"open": 100, "high": 111, "low": 99, "close": 100, "volume": 1}
config = BacktestConfig(symbols=["BTCUSD"], regime_tag=True, lookback_days=1)

# Manually test regime computation on the history that _candidate would see.
df = frame(data)
# At signal time (bar 50), history is df.iloc[:51] (bars 0-50).
history = df.iloc[:51]
print("history len:", len(history))
regime = backtest_engine._compute_regime(history, config)
print("regime:", regime)

report = run_backtest({"BTCUSD": df}, config)
print("accepted:", report["signal_flow"]["accepted_setups"])
print("trades:", len(report["trades"]))
for t in report["trades"]:
    print("  trade regime_vol_pct:", t.get("regime_vol_percentile"),
          "outcome:", t.get("outcome"))
mp.undo()
