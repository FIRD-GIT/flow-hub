"""Stage 2 tests: instrument profiles, costs, session filters, risk limits, manifest."""

from datetime import datetime, timedelta, time
import pandas as pd
import pytest
from app.services import backtest_engine
from app.services.backtest_engine import BacktestConfig, run_backtest
from app.models.instrument_profile import load_instrument_profiles
from app.services.risk_engine import InstrumentRiskLimits, GlobalRiskLimits

BASE = datetime(2026, 1, 1)

def frame(rows):
    return pd.DataFrame(rows, index=[BASE + timedelta(minutes=15 * i) for i in range(len(rows))])

def rows(count=35, price=100):
    return [{"open": price, "high": price + 1, "low": price - 1, "close": price, "volume": 1} for _ in range(count)]

def cfg(symbols=None, **kwargs):
    return BacktestConfig(symbols=symbols or ["BTCUSD"], lookback_days=1, **kwargs)

def patch_candidates(monkeypatch, plans):
    def candidate(symbol, history, timestamp, config=None):
        st = plans.get(symbol, {}).get(timestamp)
        if not st:
            return None
        return {"symbol": symbol, "signal_type": st, "entry": 100.0,
                "stop_loss": 95.0 if st == "long" else 105.0,
                "take_profit": 110.0 if st == "long" else 90.0,
                "smc_reasons": ["fixture"], "timestamp": timestamp}
    monkeypatch.setattr(backtest_engine, "_candidate", candidate)

class TestInstrumentProfiles:
    def test_load_all_instruments(self):
        profiles = load_instrument_profiles()
        for sym in ["XAUUSD", "US30", "BTCUSD", "ETHUSD", "EURUSD"]:
            assert sym in profiles

    def test_profile_fields(self):
        profiles = load_instrument_profiles()
        for symbol, profile in profiles.items():
            assert profile.symbol == symbol
            assert profile.point_value > 0
            assert profile.fee_percent_per_side >= 0
            assert profile.slippage_percent_per_side >= 0
            assert profile.risk_percent_per_trade > 0
            assert len(profile.session_windows) > 0

    def test_session_windows_valid(self):
        profiles = load_instrument_profiles()
        for symbol, profile in profiles.items():
            for w in profile.session_windows:
                s = time.fromisoformat(w.start)
                e = time.fromisoformat(w.end)
                assert s <= e, f"Bad window for {symbol}"
                assert w.timezone in ("UTC", "America/New_York")

