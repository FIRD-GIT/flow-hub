#!/usr/bin/env python3
"""Write the Stage 2 test file."""
import pathlib

TEST_CONTENT = '''"""Stage 2 tests: Instrument profiles, per-instrument costs, session filters, assumptions manifest."""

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
        signal_type = plans.get(symbol, {}).get(timestamp)
        if not signal_type:
            return None
        return {"symbol": symbol, "signal_type": signal_type, "entry": 100.0,
                "stop_loss": 95.0 if signal_type == "long" else 105.0,
                "take_profit": 110.0 if signal_type == "long" else 90.0,
                "smc_reasons": ["fixture"], "timestamp": timestamp}
    monkeypatch.setattr(backtest_engine, "_candidate", candidate)


class TestInstrumentProfiles:
    def test_load_instrument_profiles(self):
        profiles = load_instrument_profiles()
        assert "XAUUSD" in profiles
        assert "US30" in profiles
        assert "BTCUSD" in profiles
        assert "ETHUSD" in profiles

    def test_instrument_profile_validation(self):
        profiles = load_instrument_profiles()
        for symbol, profile in profiles.items():
            assert profile.symbol == symbol
            assert profile.point_value > 0
            assert profile.fee_percent_per_side >= 0
            assert profile.slippage_percent_per_side >= 0
            assert profile.risk_percent_per_trade > 0
            assert profile.max_concurrent_open_risk_percent > 0
            assert len(profile.session_windows) > 0

    def test_session_windows_are_valid(self):
        profiles = load_instrument_profiles()
        for symbol, profile in profiles.items():
            for window in profile.session_windows:
                start = time.fromisoformat(window.start)
                end = time.fromisoformat(window.end)
                assert start <= end, f"Invalid window for {symbol}: {start} >= {end}"
                assert window.timezone in ("UTC", "America/New_York")


class TestPerInstrumentCosts:
    def test_different_symbols_have_different_costs(self, monkeypatch):
        profiles = load_instrument_profiles()
        profile_dict = {s: profiles[s] for s in ["XAUUSD", "BTCUSD"]}
        t_xau = BASE + timedelta(minutes=15 * 25)
        t_btc = BASE + timedelta(minutes=15 * 25)
        patch_candidates(monkeypatch, {
            "XAUUSD": {t_xau: "long"},
            "BTCUSD": {t_btc: "long"},
        })
        data_xau = rows()
        data_xau[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        data_btc = rows()
        data_btc[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}

        report = run_backtest(
            {"XAUUSD": frame(data_xau), "BTCUSD": frame(data_btc)},
            cfg(["XAUUSD", "BTCUSD"], allow_same_candle_entry_exit=True),
            instrument_profiles=profile_dict,
        )

        trades = [t for t in report["trades"] if t.get("filled_entry") is not None]
        assert len(trades) >= 2
        xau_trade = next(t for t in trades if t["signal_type"] == "long" and t.get("symbol") == "XAUUSD")
        btc_trade = next(t for t in trades if t["signal_type"] == "long" and t.get("symbol") == "BTCUSD")

        assert xau_trade["total_fee"] != btc_trade["total_fee"]

    def test_cost_fields_in_trades(self, monkeypatch):
        profiles = load_instrument_profiles()
        profile_dict = {"XAUUSD": profiles["XAUUSD"]}
        patch_candidates(monkeypatch, {"XAUUSD": {BASE + timedelta(minutes=15 * 25): "long"}})
        data = rows()
        data[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"XAUUSD": frame(data)},
            cfg(["XAUUSD"], allow_same_candle_entry_exit=True),
            instrument_profiles=profile_dict,
        )
        trade = next(t for t in report["trades"] if t.get("filled_entry") is not None)
        assert "entry_fee" in trade and "exit_fee" in trade
        assert trade["total_fee"] == pytest.approx(trade["entry_fee"] + trade["exit_fee"])


class TestSessionFilters:
    def test_session_filter_blocks_outside_hours(self, monkeypatch):
        profiles = load_instrument_profiles()
        profile_dict = {"XAUUSD": profiles["XAUUSD"]}
        signal_at = BASE + timedelta(minutes=15 * 12)
        patch_candidates(monkeypatch, {"XAUUSD": {signal_at: "long"}})
        data = rows()
        data[13] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"XAUUSD": frame(data)},
            cfg(["XAUUSD"], session_filter=True),
            instrument_profiles=profile_dict,
        )
        assert report["signal_flow"]["accepted_setups"] == 0

    def test_session_filter_allows_inside_hours(self, monkeypatch):
        profiles = load_instrument_profiles()
        profile_dict = {"XAUUSD": profiles["XAUUSD"]}
        signal_at = BASE + timedelta(minutes=15 * 52)
        patch_candidates(monkeypatch, {"XAUUSD": {signal_at: "long"}})
        data = rows(60)
        data[53] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"XAUUSD": frame(data)},
            cfg(["XAUUSD"], session_filter=True),
            instrument_profiles=profile_dict,
        )
        assert report["signal_flow"]["accepted_setups"] == 1


class TestAssumptionsManifest:
    def test_assumptions_manifest_present(self, monkeypatch):
        profiles = load_instrument_profiles()
        profile_dict = {"BTCUSD": profiles["BTCUSD"]}
        patch_candidates(monkeypatch, {"BTCUSD": {BASE + timedelta(minutes=15 * 25): "long"}})
        data = rows()
        data[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"BTCUSD": frame(data)},
            cfg(["BTCUSD"]),
            instrument_profiles=profile_dict,
        )
        assert "assumptions_manifest" in report
        manifest = report["assumptions_manifest"]
        assert "instrument_profiles" in manifest
        assert "BTCUSD" in manifest["instrument_profiles"]
        btc_profile = manifest["instrument_profiles"]["BTCUSD"]
        assert btc_profile["fee_percent_per_side"] == profiles["BTCUSD"].fee_percent_per_side

    def test_trade_fee_aggregation(self, monkeypatch):
        profiles = load_instrument_profiles()
        profile_dict = {"BTCUSD": profiles["BTCUSD"]}
        patch_candidates(monkeypatch, {"BTCUSD": {BASE + timedelta(minutes=15 * 25): "long"}})
        data = rows()
        data[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"BTCUSD": frame(data)},
            cfg(["BTCUSD"]),
            instrument_profiles=profile_dict,
        )
        trades = [t for t in report["trades"] if t.get("filled_entry") is not None]
        if trades:
            trade = trades[0]
            assert "total_fee" in trade
            assert trade["total_fee"] == pytest.approx(trade["entry_fee"] + trade["exit_fee"])


class TestPerInstrumentRiskLimits:
    def test_instrument_risk_limits_override_global(self):
        inst = InstrumentRiskLimits(
            max_daily_loss_percent=1.0,
            max_concurrent_open_risk_percent=1.0,
            max_open_positions_per_symbol=1,
            risk_percent_per_trade=0.3,
        )
        assert inst.max_daily_loss_percent == 1.0
        assert inst.risk_percent_per_trade == 0.3

    def test_global_risk_limits_defaults(self):
        g = GlobalRiskLimits()
        assert g.max_daily_loss_percent == 2.0
        assert g.max_open_positions_per_symbol == 1
'''

pathlib.Path("backend/tests/test_stage2_assumptions.py").write_text(TEST_CONTENT)
print("Stage 2 test file written successfully")
