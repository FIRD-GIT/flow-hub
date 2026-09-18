"""Stage 2 tests: Instrument profiles, per-instrument costs, session filters, assumptions manifest, risk limits."""

from datetime import datetime, timedelta, time

import pandas as pd
import pytest

from app.services import backtest_engine
from app.services.backtest_engine import BacktestConfig, run_backtest
from app.models.instrument_profile import load_instrument_profiles
from app.services.risk_engine import InstrumentRiskLimits, GlobalRiskLimits

BASE = datetime(2026, 1, 1)


def _frame(rows):
    return pd.DataFrame(rows, index=[BASE + timedelta(minutes=15 * i) for i in range(len(rows))])


def _rows(count=35, price=100):
    return [{"open": price, "high": price + 1, "low": price - 1, "close": price, "volume": 1} for _ in range(count)]


def _cfg(symbols=None, **kwargs):
    return BacktestConfig(symbols=symbols or ["BTCUSD"], lookback_days=1, **kwargs)


def _patch_candidates(monkeypatch, plans):
    """Monkeypatch _candidate to return signals only for the given timestamps."""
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
    def test_load_all_symbols(self):
        profiles = load_instrument_profiles()
        for sym in ["BTCUSD", "ETHUSD", "XAUUSD", "US30", "EURUSD"]:
            assert sym in profiles, f"{sym} missing from profiles"

    def test_profile_fields(self):
        profiles = load_instrument_profiles()
        for symbol, profile in profiles.items():
            assert profile.symbol == symbol
            assert profile.point_value > 0
            assert profile.fee_percent_per_side >= 0
            assert profile.slippage_percent_per_side >= 0
            assert profile.risk_percent_per_trade > 0
            assert profile.max_concurrent_open_risk_percent > 0
            assert len(profile.session_windows) > 0

    def test_session_windows_valid(self):
        profiles = load_instrument_profiles()
        for symbol, profile in profiles.items():
            for w in profile.session_windows:
                start = time.fromisoformat(w.start)
                end = time.fromisoformat(w.end)
                assert start <= end, f"Invalid window for {symbol}: {start} >= {end}"
                assert w.timezone in ("UTC", "America/New_York")


class TestPerInstrumentCosts:
    def test_different_costs_per_symbol(self, monkeypatch):
        profiles = load_instrument_profiles()
        prof = {s: profiles[s] for s in ["XAUUSD", "BTCUSD"]}
        t = BASE + timedelta(minutes=15 * 25)
        _patch_candidates(monkeypatch, {"XAUUSD": {t: "long"}, "BTCUSD": {t: "long"}})
        dx = _rows(); dx[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        db = _rows(); db[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"XAUUSD": _frame(dx), "BTCUSD": _frame(db)},
            _cfg(["XAUUSD", "BTCUSD"], allow_same_candle_entry_exit=True),
            instrument_profiles=prof,
        )
        trades = [t for t in report["trades"] if t.get("filled_entry") is not None]
        assert len(trades) >= 2
        xau = next(t for t in trades if t.get("symbol") == "XAUUSD")
        btc = next(t for t in trades if t.get("symbol") == "BTCUSD")
        assert xau["total_fee"] != btc["total_fee"]

    def test_fees_present(self, monkeypatch):
        profiles = load_instrument_profiles()
        prof = {"XAUUSD": profiles["XAUUSD"]}
        _patch_candidates(monkeypatch, {"XAUUSD": {BASE + timedelta(minutes=15 * 25): "long"}})
        d = _rows(); d[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"XAUUSD": _frame(d)},
            _cfg(["XAUUSD"], allow_same_candle_entry_exit=True),
            instrument_profiles=prof,
        )
        trade = next(t for t in report["trades"] if t.get("filled_entry") is not None)
        assert "entry_fee" in trade and "exit_fee" in trade
        assert trade["total_fee"] == pytest.approx(trade["entry_fee"] + trade["exit_fee"])


class TestSessionFilters:
    def test_blocks_outside_hours(self, monkeypatch):
        profiles = load_instrument_profiles()
        prof = {"XAUUSD": profiles["XAUUSD"]}
        # XAUUSD session windows: 08:00-10:00, 13:00-15:00 UTC
        # Signal at 03:00 UTC (180 minutes) = outside both windows
        _patch_candidates(monkeypatch, {"XAUUSD": {BASE + timedelta(minutes=180): "long"}})
        d = _rows(); d[13] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"XAUUSD": _frame(d)},
            _cfg(["XAUUSD"], session_filter=True),
            instrument_profiles=prof,
        )
        assert report["signal_flow"]["accepted_setups"] == 0

    def test_allows_inside_hours(self, monkeypatch):
        profiles = load_instrument_profiles()
        prof = {"XAUUSD": profiles["XAUUSD"]}
        # Signal at 13:00 UTC (780 minutes) = inside 13:00-15:00 window
        _patch_candidates(monkeypatch, {"XAUUSD": {BASE + timedelta(minutes=780): "long"}})
        d = _rows(60); d[53] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"XAUUSD": _frame(d)},
            _cfg(["XAUUSD"], session_filter=True),
            instrument_profiles=prof,
        )
        assert report["signal_flow"]["accepted_setups"] == 1


class TestSessionTimezoneConversion:
    """US30 session windows are expressed in America/New_York; the engine must
    convert naive-UTC candidate timestamps into the window's own timezone
    (fix for the US30 session gating: 09:30-16:00 must mean NY time, not UTC)."""

    def _profiles(self, symbol):
        profiles = load_instrument_profiles()
        return {symbol: profiles[symbol]}

    def test_us30_ny_window_converts_from_utc(self, monkeypatch):
        # January 2026: EST = UTC-5.
        # 14:30 UTC == 09:30 America/New_York -> first allowed minute.
        allowed_ts = BASE + timedelta(minutes=15 * 58)
        # 14:15 UTC == 09:15 America/New_York -> before the open, blocked.
        blocked_ts = BASE + timedelta(minutes=15 * 57)
        _patch_candidates(monkeypatch, {"US30": {allowed_ts: "long", blocked_ts: "long"}})
        report = run_backtest(
            {"US30": _frame(_rows(70))},
            _cfg(["US30"], session_filter=True),
            instrument_profiles=self._profiles("US30"),
        )
        assert report["signal_flow"]["accepted_setups"] == 1

    def test_utc_windows_behave_unchanged(self, monkeypatch):
        # XAU killzones are UTC: 08:15 UTC allowed, 07:45 UTC blocked.
        allowed_ts = BASE + timedelta(minutes=15 * 33)
        blocked_ts = BASE + timedelta(minutes=15 * 31)
        _patch_candidates(monkeypatch, {"XAUUSD": {allowed_ts: "long", blocked_ts: "long"}})
        report = run_backtest(
            {"XAUUSD": _frame(_rows(70))},
            _cfg(["XAUUSD"], session_filter=True),
            instrument_profiles=self._profiles("XAUUSD"),
        )
        assert report["signal_flow"]["accepted_setups"] == 1


class TestAssumptionsManifest:
    def test_manifest_present(self, monkeypatch):
        profiles = load_instrument_profiles()
        prof = {"BTCUSD": profiles["BTCUSD"]}
        _patch_candidates(monkeypatch, {"BTCUSD": {BASE + timedelta(minutes=15 * 25): "long"}})
        d = _rows(); d[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        report = run_backtest(
            {"BTCUSD": _frame(d)}, _cfg(["BTCUSD"]),
            instrument_profiles=prof,
        )
        assert "assumptions_manifest" in report
        m = report["assumptions_manifest"]
        assert "instrument_profiles" in m and "BTCUSD" in m["instrument_profiles"]
        assert m["instrument_profiles"]["BTCUSD"]["fee_percent_per_side"] == profiles["BTCUSD"].fee_percent_per_side
        trades = [t for t in report["trades"] if t.get("filled_entry") is not None]
        if trades:
            t = trades[0]
            assert "total_fee" in t
            assert t["total_fee"] == pytest.approx(t["entry_fee"] + t["exit_fee"])


class TestPerInstrumentRiskLimits:
    def test_instrument_limits(self):
        il = InstrumentRiskLimits(max_daily_loss_percent=1.0, max_concurrent_open_risk_percent=1.0,
                                  max_open_positions_per_symbol=1, risk_percent_per_trade=0.3)
        assert il.max_daily_loss_percent == 1.0
        assert il.risk_percent_per_trade == 0.3

    def test_global_defaults(self):
        g = GlobalRiskLimits()
        assert g.max_daily_loss_percent == 2.0
        assert g.max_open_positions_per_symbol == 1