"""Stage 4A multi-window walk-forward evaluator tests.

Proves mechanical correctness of run_walk_forward_windows: validation,
strictly chronological non-overlapping windows with complete coverage,
caller data/config immutability, determinism, and aggregate arithmetic
(pooled win rate, summed P&L, worst-window identification, net profit
factor) against a fixture with known per-window outcomes.

These tests prove evaluator mechanics only - they make no profitability or
robustness claim about the strategy.
"""
from dataclasses import asdict
from datetime import datetime

import pandas as pd
import pytest

from app.services.backtest_engine import run_walk_forward_windows
from tests.test_backtest_engine import BASE, cfg, frame, patch_candidates, rows

# 150 bars -> 3 windows of 50. Warm-up consumes the first 25 bars of each
# window, so signals start at window_start + 26.
TP_EXIT = {"open": 100, "high": 111, "low": 99, "close": 100, "volume": 1}
SL_EXIT = {"open": 100, "high": 101, "low": 94, "close": 100, "volume": 1}
W1_SIGNALS = [26, 30, 34, 38]                    # all take-profit -> 4 winners
W2_SIGNALS = [76, 80, 84]                        # all stop-loss   -> 3 losers
W3_SIGNALS = [126, 130, 134, 138, 142]           # TP,TP,SL,TP,SL  -> 3W / 2L
SIGNALS = W1_SIGNALS + W2_SIGNALS + W3_SIGNALS
EXIT_AT_TP = set(W1_SIGNALS) | {126, 130, 138}


def mixed_fixture():
    data = rows(150)
    for s in SIGNALS:
        data[s + 2] = dict(TP_EXIT if s in EXIT_AT_TP else SL_EXIT)
    return data


def plans_dict():
    return {"BTCUSD": {BASE + pd.Timedelta(minutes=15 * s): "long" for s in SIGNALS}}


def run_windows(monkeypatch, data=None, config=None, n_windows=3):
    patch_candidates = None  # noqa: F841 - clarity only
    from tests.test_backtest_engine import patch_candidates
    patch_candidates(monkeypatch, plans_dict())
    return run_walk_forward_windows(
        data or {"BTCUSD": frame(mixed_fixture())},
        config or cfg(),
        "BTCUSD",
        n_windows,
    )


def test_windows_validates_inputs(monkeypatch):
    from tests.test_backtest_engine import patch_candidates
    data = {"BTCUSD": frame(rows(200))}
    with pytest.raises(ValueError, match="not found in data"):
        run_walk_forward_windows(data, cfg(), "ETHUSD", 3)
    for bad in (1, 0, -2, 2.5, True):
        with pytest.raises(ValueError, match="n_windows"):
            run_walk_forward_windows(data, cfg(), "BTCUSD", bad)
    # 74 bars < 3 x 25 warm-up bars per window.
    with pytest.raises(ValueError, match="not enough rows"):
        run_walk_forward_windows({"BTCUSD": frame(rows(74))}, cfg(), "BTCUSD", 3)
    # Malformed frame (missing close) surfaces the engine's clear error.
    broken = frame(rows(150)).drop(columns=["close"])
    with pytest.raises(ValueError, match="missing columns"):
        run_windows(monkeypatch, data={"BTCUSD": broken})


def test_windows_chronological_non_overlapping_complete(monkeypatch):
    result = run_windows(monkeypatch)
    original = {"BTCUSD": frame(mixed_fixture())}
    original_snapshot = original["BTCUSD"].copy()
    config = cfg()
    config_snapshot = asdict(config)
    result = run_walk_forward_windows(original, config, "BTCUSD", 3)

    assert len(result["windows"]) == 3
    assert sum(w["bars"] for w in result["windows"]) == 150
    for first, second in zip(result["windows"], result["windows"][1:]):
        assert datetime.fromisoformat(first["end"]) < datetime.fromisoformat(second["start"])
    assert result["windows"][0]["bars"] == 50
    assert result["windows"][-1]["end"] == pd.Timestamp(BASE + pd.Timedelta(minutes=15 * 149)).isoformat()
    pd.testing.assert_frame_equal(original["BTCUSD"], original_snapshot)
    assert asdict(config) == config_snapshot


def test_windows_reports_are_reproducible(monkeypatch):
    first = run_windows(monkeypatch)
    second = run_windows(monkeypatch)
    assert first["windows"] == second["windows"]
    assert first["aggregate"] == second["aggregate"]


def test_windows_aggregate_correctness(monkeypatch):
    result = run_windows(monkeypatch)
    windows = result["windows"]
    aggregate = result["aggregate"]

    # Per-window trade counts match the fixture design (4 winners, 3 losers,
    # 3W/2L mixed) and each window's trades resolved inside its own segment.
    assert [w["trades"] for w in windows] == [4, 3, 5]
    assert all(w["resolved_trades"] == w["trades"] for w in windows)

    # Aggregate arithmetic: sums recomputed from the per-window rows.
    assert aggregate["total_trades"] == 12
    assert aggregate["net_pnl_usd"] == pytest.approx(
        sum(w["net_pnl_usd"] for w in windows), abs=1e-6)
    assert aggregate["pooled_win_rate_percent"] == pytest.approx(7 / 12 * 100.0, abs=1e-9)
    assert aggregate["windows_negative"] == 1
    assert aggregate["windows_positive"] == 2
    assert aggregate["worst_window"] == 2  # the all-loser window
    assert aggregate["profit_factor"] is not None and aggregate["profit_factor"] > 1.0
    # Window 1 has no losing trades -> net profit factor is None there.
    assert windows[0]["profit_factor"] is None
    # Direction breakdown: the fixture is long-only.
    assert aggregate["total_trades"] == sum(w["long_trades"] for w in windows)
    assert sum(w["short_trades"] for w in windows) == 0
    # Aggregate max/mean drawdown reconcile with the per-window values.
    assert aggregate["max_window_drawdown_percent"] == max(
        w["maximum_drawdown_percent"] for w in windows)
