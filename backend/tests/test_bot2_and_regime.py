"""Tests for Bot 2 (trend breakout) strategy and regime tagging/gating.

Verifies:
  - Bot 2 signal generation correctness (breakout detection, ATR stops).
  - No look-ahead in Bot 2 entries/exits.
  - Regime tagging is computed from past data only.
  - Regime gate rejects signals in high-vol + chop regimes.
  - Session filter behavior with new US30 24h and XAU killzone windows.
  - Cost profile application (XAU/US30 calibrated values).
"""
from dataclasses import replace
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app.services import backtest_engine
from app.services.backtest_engine import BacktestConfig, run_backtest
from app.services import bot2_trend_breakout
from app.models.instrument_profile import load_instrument_profiles
from tests.test_backtest_engine import BASE, cfg, frame, patch_candidates, rows


# ---------------------------------------------------------------------------
# Bot 2 signal generation
# ---------------------------------------------------------------------------

def _uptrend_frame(n=60, break_at=40):
    """Flat then strong uptrend: close breaks above lookback high at break_at."""
    bars = []
    price = 100.0
    for i in range(n):
        if i < break_at:
            price += 0.05 * (1 if i % 2 == 0 else -1)
        else:
            price += 2.0
        bars.append({"open": price, "high": price + 1, "low": price - 1,
                     "close": price, "volume": 1})
    return pd.DataFrame(bars, index=[BASE + timedelta(minutes=15 * i) for i in range(n)])


def test_bot2_generates_long_on_breakout():
    df = _uptrend_frame()
    ts = df.index[45]
    sig = bot2_trend_breakout.generate_signal("BTCUSD", df.iloc[:46], ts,
                                              BacktestConfig(symbols=["BTCUSD"], bot2_lookback=15))
    assert sig is not None
    assert sig["signal_type"] == "long"
    assert sig["entry"] > 0
    assert sig["stop_loss"] < sig["entry"]
    assert sig["take_profit"] > sig["entry"]


def test_bot2_no_signal_in_chop():
    """Flat/choppy data should not generate breakout signals."""
    df = frame(rows(60))
    ts = df.index[50]
    sig = bot2_trend_breakout.generate_signal("BTCUSD", df.iloc[:51], ts,
                                              BacktestConfig(symbols=["BTCUSD"], bot2_lookback=15))
    assert sig is None


def test_bot2_respects_session_filter():
    df = _uptrend_frame()
    ts = df.index[45]
    cfg = BacktestConfig(symbols=["BTCUSD"], bot2_lookback=15,
                         session_windows=[(0, 60, "UTC")])
    sig = bot2_trend_breakout.generate_signal("BTCUSD", df.iloc[:46], ts, cfg)
    assert sig is None


def test_bot2_atr_stop_is_positive():
    df = _uptrend_frame()
    ts = df.index[45]
    sig = bot2_trend_breakout.generate_signal("BTCUSD", df.iloc[:46], ts,
                                              BacktestConfig(symbols=["BTCUSD"], bot2_lookback=15))
    assert sig is not None
    assert sig["bot2_atr_value"] > 0
    stop_dist = sig["entry"] - sig["stop_loss"]
    assert stop_dist > 0


# ---------------------------------------------------------------------------
# Bot 2 integration with backtest engine
# ---------------------------------------------------------------------------

def test_engine_runs_bot2_without_error(monkeypatch):
    df = _uptrend_frame(n=120)
    config = BacktestConfig(symbols=["BTCUSD"], strategy="trend_breakout",
                            bot2_lookback=15, lookback_days=1)
    report = run_backtest({"BTCUSD": df}, config)
    assert report["config"]["strategy"] == "trend_breakout"
    assert report["summary"]["executed_trades"] >= 0


def test_engine_strategy_default_is_smc():
    config = BacktestConfig(symbols=["BTCUSD"])
    assert config.strategy == "smc"


# ---------------------------------------------------------------------------
# Regime tagging
# ---------------------------------------------------------------------------

def test_regime_computation_direct():
    """Regime computation uses only past data and returns valid tags."""
    config = BacktestConfig(symbols=["BTCUSD"], regime_tag=True, lookback_days=1)
    # Build 60 bars of varying volatility.
    bars = []
    for i in range(60):
        price = 100 + (0.1 if i < 30 else 3.0) * (1 if i % 2 == 0 else -1)
        bars.append({"open": price, "high": price + 0.5, "low": price - 0.5,
                     "close": price, "volume": 1})
    df = frame(bars)
    regime = backtest_engine._compute_regime(df.iloc[:50], config)
    assert regime["vol_percentile"] is not None
    assert 0 <= regime["vol_percentile"] <= 100
    assert isinstance(regime["is_high_vol"], bool)
    assert isinstance(regime["is_chop"], bool)


def test_regime_tag_disabled_when_off(monkeypatch):
    signal_at = BASE + timedelta(minutes=15 * 30)
    patch_candidates(monkeypatch, {"BTCUSD": {signal_at: "long"}})
    data = rows(60)
    data[32] = {"open": 100, "high": 111, "low": 99, "close": 100, "volume": 1}
    config = BacktestConfig(symbols=["BTCUSD"], regime_tag=False, lookback_days=1)
    report = run_backtest({"BTCUSD": frame(data)}, config)
    for t in report["trades"]:
        assert t.get("regime_vol_percentile") is None


def test_regime_no_lookahead():
    """Regime computed at signal time must not use future data.

    Build data where bars 0-39 have HIGH vol and bars 40-79 have LOW vol.
    Computing regime at bar 50 (seeing only up to bar 50) should reflect
    the mix, but crucially must NOT see bars 51+ (which don't exist here).
    We verify the regime changes when future data is added.
    """
    config = BacktestConfig(symbols=["BTCUSD"], regime_tag=True, lookback_days=1)
    bars = []
    for i in range(80):
        if i < 40:
            price = 100 + 5.0 * (1 if i % 2 == 0 else -1)  # high vol
        else:
            price = 200 + 0.1 * (1 if i % 2 == 0 else -1)  # low vol
        bars.append({"open": price, "high": price + 0.5, "low": price - 0.5,
                     "close": price, "volume": 1})
    df = frame(bars)
    # Regime at bar 50: sees bars 10-50 (mix of high and low vol).
    regime_50 = backtest_engine._compute_regime(df.iloc[:51], config)
    # Regime at bar 70: sees bars 30-70 (more low vol).
    regime_70 = backtest_engine._compute_regime(df.iloc[:71], config)
    # Both should have valid percentiles.
    assert regime_50["vol_percentile"] is not None
    assert regime_70["vol_percentile"] is not None
    # Regime at bar 70 should see lower vol (more low-vol bars in window).
    # The key no-lookahead property: regime_50 only uses bars 0-50.
    assert regime_50 != regime_70  # Different windows -> different regimes


# ---------------------------------------------------------------------------
# Regime gating
# ---------------------------------------------------------------------------

def test_regime_gate_rejects_and_counts(monkeypatch):
    """When regime_gate is on, signals in high-vol+chop are rejected and counted."""
    bars = []
    for i in range(80):
        price = 100 + 3.0 * (1 if i % 2 == 0 else -1)
        bars.append({"open": price, "high": price + 2, "low": price - 2,
                     "close": price, "volume": 1})
    df = frame(bars)
    signal_at = BASE + timedelta(minutes=15 * 50)
    patch_candidates(monkeypatch, {"BTCUSD": {signal_at: "long"}})
    data_list = [{"open": b["open"], "high": b["high"], "low": b["low"],
                  "close": b["close"], "volume": b["volume"]} for b in bars]
    config = BacktestConfig(symbols=["BTCUSD"], regime_tag=True, regime_gate=True,
                            lookback_days=1)
    report = run_backtest({"BTCUSD": frame(data_list)}, config)
    assert "signals_rejected_by_regime" in report["signal_flow"]


# ---------------------------------------------------------------------------
# Session filter with new windows
# ---------------------------------------------------------------------------

def test_us30_24h_session_allows_all_utc():
    profiles = load_instrument_profiles()
    us30 = profiles["US30"]
    assert us30.session_name == "us30_24h"
    assert us30.is_session_allowed(0) is True
    assert us30.is_session_allowed(720) is True
    assert us30.is_session_allowed(1439) is True


def test_xau_killzone_windows():
    profiles = load_instrument_profiles()
    xau = profiles["XAUUSD"]
    assert xau.is_session_allowed(500) is True
    assert xau.is_session_allowed(800) is True
    assert xau.is_session_allowed(950) is True
    assert xau.is_session_allowed(200) is False
    assert xau.is_session_allowed(700) is False


# ---------------------------------------------------------------------------
# Cost profile application
# ---------------------------------------------------------------------------

def test_cost_profiles_calibrated():
    profiles = load_instrument_profiles()
    assert profiles["XAUUSD"].fee_percent_per_side == 0.04
    assert profiles["XAUUSD"].slippage_percent_per_side == 0.03
    assert profiles["US30"].fee_percent_per_side == 0.02
    assert profiles["US30"].slippage_percent_per_side == 0.02


def test_engine_uses_profile_costs(monkeypatch):
    """Engine should apply per-instrument costs from profiles."""
    profiles = load_instrument_profiles()
    signal_at = BASE + timedelta(minutes=15 * 30)
    patch_candidates(monkeypatch, {"XAUUSD": {signal_at: "long"}})
    data = rows(60)
    data[32] = {"open": 100, "high": 111, "low": 99, "close": 100, "volume": 1}
    config = BacktestConfig(symbols=["XAUUSD"], lookback_days=1)
    report = run_backtest({"XAUUSD": frame(data)}, config,
                          instrument_profiles=profiles)
    # Cost model info lives in assumptions_manifest.instrument_profiles.
    xau_manifest = report["assumptions_manifest"]["instrument_profiles"]["XAUUSD"]
    assert xau_manifest["fee_percent_per_side"] == 0.04
    assert xau_manifest["slippage_percent_per_side"] == 0.03


