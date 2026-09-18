"""Stage 4.0 end-of-data accounting tests.

Before this repair, positions still open after the final bar silently
vanished: no ledger row, no realised P&L, no equity effect. These tests pin
the conservative force-close policy: close on the last available bar at its
close price with normal adverse slippage and exit fee, outcome/exit_reason
"end_of_data", counted in the ledger and realised P&L but excluded from the
tp/sl win rate. Deterministic fixtures only.
"""
from datetime import timedelta

import pytest

from app.services.backtest_engine import _slip, run_backtest
from tests.test_backtest_engine import BASE, cfg, frame, patch_candidates, rows

SIGNAL_AT = BASE + timedelta(minutes=15 * 25)


def run_flat(monkeypatch, signal_type, **config_overrides):
    """Signal at candle 25; entry fills on flat candle 26; TP/SL are never
    touched afterwards, so the position is still open at end of data."""
    patch_candidates(monkeypatch, {"BTCUSD": {SIGNAL_AT: signal_type}})
    return run_backtest({"BTCUSD": frame(rows(40))}, cfg(**config_overrides))


def test_long_open_position_force_closed_at_end(monkeypatch):
    report = run_flat(monkeypatch, "long")
    closes = [t for t in report["trades"] if t["outcome"] == "end_of_data"]
    assert len(closes) == 1
    trade = closes[0]
    assert trade["exit_reason"] == "end_of_data"
    assert trade["entry_timestamp"] == BASE + timedelta(minutes=15 * 26)
    assert trade["exit_timestamp"] == BASE + timedelta(minutes=15 * 39)
    assert trade["filled_exit"] == pytest.approx(_slip(100.0, "long", 0.05, entry=False))
    assert trade["ambiguous_candle"] is False
    assert trade["net_pnl_usd"] < 0  # adverse slippage turns a flat close into a small loss
    assert report["summary"]["end_of_data_closes"] == 1
    # Win rate excludes end_of_data (no tp/sl verdict); realised PnL includes it.
    assert report["summary"]["win_rate_percent"] == 0.0
    assert report["summary"]["net_pnl_usd"] == pytest.approx(trade["net_pnl_usd"])
    assert report["summary"]["final_equity"] == pytest.approx(10000.0 + trade["net_pnl_usd"])
    assert report["equity_curve"][-1]["equity"] == pytest.approx(report["summary"]["final_equity"])


def test_short_open_position_force_closed_at_end(monkeypatch):
    report = run_flat(monkeypatch, "short")
    closes = [t for t in report["trades"] if t["outcome"] == "end_of_data"]
    assert len(closes) == 1
    trade = closes[0]
    assert trade["exit_reason"] == "end_of_data"
    assert trade["filled_exit"] == pytest.approx(_slip(100.0, "short", 0.05, entry=False))
    assert trade["net_pnl_usd"] < 0
    assert report["summary"]["end_of_data_closes"] == 1


def test_no_open_positions_left_unaccounted(monkeypatch):
    report = run_flat(monkeypatch, "long")
    flow, summary = report["signal_flow"], report["summary"]
    filled = [t for t in report["trades"] if t["filled_entry"] is not None]
    # Every fill reaches the ledger exactly once, with a known exit reason.
    assert len(filled) == flow["triggered_trades"] == summary["executed_trades"]
    assert all(t["exit_reason"] in ("tp", "sl", "end_of_data") for t in filled)
    assert len(report["trades"]) == flow["triggered_trades"] + flow["not_triggered_setups"]
    # Ledger PnL reconciles with equity accounting.
    assert summary["final_equity"] == pytest.approx(10000.0 + summary["net_pnl_usd"])


def test_flag_false_preserves_legacy_vanishing_behaviour(monkeypatch):
    report = run_flat(monkeypatch, "long", close_positions_at_end=False)
    assert not [t for t in report["trades"] if t["outcome"] == "end_of_data"]
    assert report["summary"]["end_of_data_closes"] == 0
    # The filled position silently vanishes (pre-repair behaviour): one fill
    # was triggered but no ledger row with a fill exists.
    assert report["signal_flow"]["triggered_trades"] == 1
    assert report["summary"]["executed_trades"] == 0
    assert report["summary"]["net_pnl_usd"] == 0.0


def test_exit_reasons_on_tp_sl_and_ambiguous(monkeypatch):
    patch_candidates(monkeypatch, {"BTCUSD": {SIGNAL_AT: "long"}})
    data = rows(40)
    data[27] = {"open": 100, "high": 111, "low": 99, "close": 100, "volume": 1}  # TP only
    report = run_backtest({"BTCUSD": frame(data)}, cfg())
    assert next(t for t in report["trades"] if t["filled_entry"] is not None)["exit_reason"] == "tp"

    data = rows(40)
    data[27] = {"open": 100, "high": 101, "low": 94, "close": 100, "volume": 1}  # SL only
    report = run_backtest({"BTCUSD": frame(data)}, cfg())
    assert next(t for t in report["trades"] if t["filled_entry"] is not None)["exit_reason"] == "sl"

    data = rows(40)
    data[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}  # TP+SL on entry candle
    report = run_backtest({"BTCUSD": frame(data)}, cfg(allow_same_candle_entry_exit=True))
    assert next(t for t in report["trades"] if t["filled_entry"] is not None)["exit_reason"] == "sl"