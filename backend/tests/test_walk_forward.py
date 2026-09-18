"""Stage 3A chronological hold-out (single-split walk-forward) tests.

Verifies mechanical correctness of run_walk_forward: input validation, a
strictly chronological non-overlapping split, caller data/config immutability,
reproducibility, and independent two-symbol execution with out-of-sample
trade timestamps confined to the test segment.

These tests prove engine mechanics only. They deliberately do NOT assert
profitability or in-sample/out-of-sample stability - on synthetic fixtures
such agreement would measure fixture design, not strategy quality.
"""
import math
from dataclasses import asdict
from datetime import datetime, timedelta

import pandas as pd
import pytest

from app.services.backtest_engine import run_walk_forward
from tests.test_backtest_engine import BASE, cfg, frame, patch_candidates, rows


def test_walk_forward_validates_inputs():
    data = {"BTCUSD": frame(rows(200))}
    with pytest.raises(ValueError, match="not found in data"):
        run_walk_forward(data, cfg(), "ETHUSD")
    for bad_ratio in (0.0, 1.0, -0.5, 1.5):
        with pytest.raises(ValueError, match="split_ratio"):
            run_walk_forward(data, cfg(), "BTCUSD", bad_ratio)
    # 40 bars at 0.5 -> test half = 20 bars < the engine's 25-bar warm-up.
    with pytest.raises(ValueError, match="warm-up"):
        run_walk_forward({"BTCUSD": frame(rows(40))}, cfg(), "BTCUSD", 0.5)
    # 40 bars at 0.1 -> train half = 4 bars < the engine's 25-bar warm-up.
    with pytest.raises(ValueError, match="warm-up"):
        run_walk_forward({"BTCUSD": frame(rows(40))}, cfg(), "BTCUSD", 0.1)


def test_walk_forward_chronological_non_overlapping_split():
    original = frame(rows(100))
    frame_snapshot = original.copy()
    config = cfg()
    config_snapshot = asdict(config)
    result = run_walk_forward({"BTCUSD": original}, config, "BTCUSD", 0.7)

    assert result["symbol"] == "BTCUSD"
    assert result["split_ratio"] == 0.7
    assert result["train_bars"] == 70 and result["test_bars"] == 30
    assert result["train_bars"] + result["test_bars"] == len(original)
    bounds = [datetime.fromisoformat(result[k]) for k in
              ("train_start", "train_end", "test_start", "test_end")]
    assert bounds[0] < bounds[1] < bounds[2] < bounds[3]
    assert result["in_sample"]["summary"]["initial_capital"] == config.initial_capital
    assert result["out_of_sample"]["summary"]["initial_capital"] == config.initial_capital
    # Caller data and caller config must be untouched.
    pd.testing.assert_frame_equal(original, frame_snapshot)
    assert asdict(config) == config_snapshot


def test_walk_forward_reports_are_reproducible(monkeypatch):
    signals = (30, 60, 90, 150, 180, 260, 290)
    plans = {"BTCUSD": {BASE + timedelta(minutes=15 * s): "long" for s in signals}}
    patch_candidates(monkeypatch, plans)
    data_rows = rows(320)  # train 224 / test 96 bars
    for s in signals:
        # Take-profit-only exit two candles after each signal, so every
        # position resolves and reaches the ledger (unresolved positions are
        # not appended by the engine's current end-of-data behaviour).
        data_rows[s + 2] = {"open": 100, "high": 111, "low": 99, "close": 100, "volume": 1}
    data = {"BTCUSD": frame(data_rows)}
    first = run_walk_forward(data, cfg(), "BTCUSD", 0.7)
    second = run_walk_forward(data, cfg(), "BTCUSD", 0.7)

    for key in ("symbol", "split_ratio", "train_bars", "test_bars",
                "train_start", "train_end", "test_start", "test_end"):
        assert first[key] == second[key]
    assert first["in_sample"]["summary"] == second["in_sample"]["summary"]
    assert first["out_of_sample"]["summary"] == second["out_of_sample"]["summary"]

    def ledger(report):
        return [(t["entry_timestamp"], t["exit_timestamp"], t["net_pnl_usd"])
                for t in report["trades"]]

    assert ledger(first["in_sample"]) == ledger(second["in_sample"])
    assert ledger(first["out_of_sample"]) == ledger(second["out_of_sample"])
    # The fixture must actually trade in both segments for this to be meaningful.
    assert first["in_sample"]["summary"]["executed_trades"] > 0
    assert first["out_of_sample"]["summary"]["executed_trades"] > 0


BTC_SIGNALS = [30, 50, 70, 90, 110, 130, 150, 170, 190, 240, 250, 260, 270, 280, 290]
XAU_SIGNALS = [35, 55, 75, 95, 115, 135, 155, 175, 195, 245, 265, 285]


def btc_fixture():
    """Long-biased deterministic fixture (entry 100, SL 95, TP 110): even
    cycles exit at the take-profit, odd at the stop. Signals in the first half
    and after the 210-bar split point; warm-up respected in both segments."""
    data = rows(300)
    for k, s in enumerate(BTC_SIGNALS):
        data[s + 2] = ({"open": 100, "high": 111, "low": 99, "close": 100, "volume": 1}
                       if k % 2 == 0 else
                       {"open": 100, "high": 101, "low": 94, "close": 100, "volume": 1})
    return data


def xau_fixture():
    """Short-biased deterministic fixture (entry 100, SL 105, TP 90): even
    cycles exit at the stop, odd at the take-profit. Entry level matches the
    shared patch_candidates fixture (flat 99-101 candles contain 100)."""
    data = rows(300)
    for k, s in enumerate(XAU_SIGNALS):
        data[s + 2] = ({"open": 100, "high": 106, "low": 99, "close": 100, "volume": 1}
                       if k % 2 == 0 else
                       {"open": 100, "high": 101, "low": 89, "close": 100, "volume": 1})
    return data


def test_walk_forward_btcusd_and_xauusd(monkeypatch):
    patch_candidates(monkeypatch, {
        "BTCUSD": {BASE + timedelta(minutes=15 * s): "long" for s in BTC_SIGNALS},
        "XAUUSD": {BASE + timedelta(minutes=15 * s): "short" for s in XAU_SIGNALS},
    })
    results = {
        "BTCUSD": run_walk_forward({"BTCUSD": frame(btc_fixture())}, cfg(), "BTCUSD", 0.7),
        "XAUUSD": run_walk_forward({"XAUUSD": frame(xau_fixture())}, cfg(), "XAUUSD", 0.7),
    }
    comparison = []
    for symbol, result in results.items():
        assert result["train_bars"] == 210 and result["test_bars"] == 90
        train_start = datetime.fromisoformat(result["train_start"])
        train_end = datetime.fromisoformat(result["train_end"])
        test_start = datetime.fromisoformat(result["test_start"])
        test_end = datetime.fromisoformat(result["test_end"])
        in_trades = [t for t in result["in_sample"]["trades"] if t["entry_timestamp"] is not None]
        out_trades = [t for t in result["out_of_sample"]["trades"] if t["entry_timestamp"] is not None]
        assert in_trades, "in-sample segment must execute trades"
        assert out_trades, "out-of-sample segment must execute trades"
        for trade in in_trades:
            assert train_start <= trade["signal_timestamp"] <= train_end
            assert train_start <= trade["entry_timestamp"] <= train_end
        for trade in out_trades:
            # Out-of-sample records cannot pre-date the test slice.
            assert test_start <= trade["signal_timestamp"] <= test_end
            assert test_start <= trade["entry_timestamp"] <= test_end
        for label, report in (("in_sample", result["in_sample"]),
                              ("out_sample", result["out_of_sample"])):
            summary = report["summary"]
            executed = summary["executed_trades"]
            win_rate = summary["win_rate_percent"]
            avg_trade_pnl = summary["net_pnl_usd"] / executed if executed else 0.0
            max_drawdown = summary["maximum_drawdown_percent"]
            assert math.isfinite(win_rate) and 0.0 <= win_rate <= 100.0
            assert math.isfinite(avg_trade_pnl)
            assert math.isfinite(max_drawdown) and max_drawdown >= 0.0
            bars = result["train_bars"] if label == "in_sample" else result["test_bars"]
            comparison.append((symbol, label, bars, executed,
                               f"{win_rate:.1f}%", f"{avg_trade_pnl:.2f}",
                               f"{max_drawdown:.2f}%"))
    # Visible with pytest -s. Research observation only - no profitability or
    # stability claim is made or asserted.
    print("\nHold-out comparison (research observation only):")
    print("symbol | segment   | bars | trades | win rate | avg trade P&L | max drawdown")
    for row in comparison:
        print(" | ".join(str(value) for value in row))
