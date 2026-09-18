from datetime import datetime, timedelta

import pandas as pd

from app.services import backtest_engine
from app.services.backtest_engine import BacktestConfig, run_backtest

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


def test_no_lookahead_and_entry_cannot_fill_signal_candle(monkeypatch):
    signal_at = BASE + timedelta(minutes=15 * 30)
    patch_candidates(monkeypatch, {"BTCUSD": {signal_at: "long"}})
    data = rows()
    data[30] = {"open": 100, "high": 101, "low": 99, "close": 100, "volume": 1}
    report = run_backtest({"BTCUSD": frame(data)}, cfg())
    assert report["signal_flow"]["accepted_setups"] == 1
    assert all(t["entry_timestamp"] != signal_at for t in report["trades"])


def test_pending_setup_blocks_duplicate_and_expires(monkeypatch):
    first, second = BASE + timedelta(minutes=15 * 25), BASE + timedelta(minutes=15 * 26)
    patch_candidates(monkeypatch, {"BTCUSD": {first: "long", second: "long"}})
    data = rows()
    for index in range(26, len(data)):
        data[index] = {"open": 98, "high": 99, "low": 97, "close": 98, "volume": 1}
    report = run_backtest({"BTCUSD": frame(data)}, cfg(signal_expiry_hours=1))
    assert report["signal_flow"]["skipped_pending_setup"] >= 1
    assert report["signal_flow"]["not_triggered_setups"] == 1


def test_open_position_blocks_duplicate(monkeypatch):
    first, second = BASE + timedelta(minutes=15 * 25), BASE + timedelta(minutes=15 * 27)
    patch_candidates(monkeypatch, {"BTCUSD": {first: "long", second: "long"}})
    data = rows(); data[26] = {"open": 100, "high": 101, "low": 99, "close": 100, "volume": 1}; data[28] = {"open": 100, "high": 111, "low": 99, "close": 110, "volume": 1}
    report = run_backtest({"BTCUSD": frame(data)}, cfg())
    assert report["signal_flow"]["skipped_open_position"] >= 1


def test_cooldown_is_enforced_when_setup_is_free(monkeypatch):
    first, second = BASE + timedelta(minutes=15 * 25), BASE + timedelta(minutes=15 * 26)
    patch_candidates(monkeypatch, {"BTCUSD": {first: "long", second: "long"}})
    data = rows(); data[26] = {"open": 100, "high": 111, "low": 99, "close": 110, "volume": 1}
    # allow_same_candle_entry_exit=True: the entry-candle TP exit frees the
    # symbol on candle 26 so the cooldown branch (not skipped_open_position)
    # is the one under test.
    report = run_backtest({"BTCUSD": frame(data)}, cfg(signal_cooldown_minutes=30, allow_same_candle_entry_exit=True))
    assert report["signal_flow"]["skipped_cooldown"] >= 1


def test_same_candle_tp_sl_is_lost_and_fee_fields_aggregate(monkeypatch):
    signal_at = BASE + timedelta(minutes=15 * 25)
    patch_candidates(monkeypatch, {"BTCUSD": {signal_at: "long"}})
    data = rows(); data[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
    # allow_same_candle_entry_exit=True: the ambiguous TP/SL candle IS the
    # entry candle, and this test exercises entry-candle resolution.
    report = run_backtest({"BTCUSD": frame(data)}, cfg(allow_same_candle_entry_exit=True))
    trade = next(t for t in report["trades"] if t["outcome"] == "lost")
    assert trade["ambiguous_candle"] is True
    assert report["signal_flow"]["ambiguous_candle_losses"] == 1
    assert trade["total_fee"] == trade["entry_fee"] + trade["exit_fee"]
    assert report["summary"]["total_fees_usd"] == sum(t["total_fee"] for t in report["trades"])


def test_short_slippage_is_unfavourable(monkeypatch):
    signal_at = BASE + timedelta(minutes=15 * 25)
    patch_candidates(monkeypatch, {"BTCUSD": {signal_at: "short"}})
    data = rows(); data[26] = {"open": 100, "high": 101, "low": 89, "close": 90, "volume": 1}
    # allow_same_candle_entry_exit=True: the short's TP (90) is inside the
    # entry candle's range, so the exit lands on the entry candle.
    report = run_backtest({"BTCUSD": frame(data)}, cfg(slippage_percent_per_side=1.0, allow_same_candle_entry_exit=True))
    trade = next(t for t in report["trades"] if t["filled_entry"] is not None)
    assert trade["filled_entry"] <= trade["intended_entry"]
    assert trade["filled_exit"] >= trade["intended_exit"]


def test_two_symbols_share_global_risk_cap(monkeypatch):
    timestamp = BASE + timedelta(minutes=15 * 25)
    patch_candidates(monkeypatch, {"BTCUSD": {timestamp: "long"}, "ETHUSD": {timestamp: "long"}})
    report = run_backtest({"BTCUSD": frame(rows()), "ETHUSD": frame(rows())}, cfg(["BTCUSD", "ETHUSD"], max_total_risk_percent=0.5))
    assert report["signal_flow"]["skipped_risk_limit"] >= 1
    assert report["signal_flow"]["maximum_concurrent_risk_percent"] <= 0.5


def test_not_triggered_excluded_from_win_rate_and_pnl(monkeypatch):
    timestamp = BASE + timedelta(minutes=15 * 25)
    patch_candidates(monkeypatch, {"BTCUSD": {timestamp: "long"}})
    data = rows()
    for index in range(26, len(data)):
        data[index] = {"open": 98, "high": 99, "low": 97, "close": 98, "volume": 1}
    report = run_backtest({"BTCUSD": frame(data)}, cfg(signal_expiry_hours=1))
    assert report["summary"]["not_triggered_trades"] == 1
    assert report["summary"]["win_rate_percent"] == 0.0
    assert report["summary"]["net_pnl_usd"] == 0.0


def test_report_keeps_required_diagnostics_and_disclaimer():
    report = run_backtest({"BTCUSD": frame(rows())}, cfg())
    required = ("raw_candidate_signals", "accepted_setups", "skipped_pending_setup", "skipped_open_position", "skipped_cooldown", "skipped_risk_limit", "triggered_trades", "not_triggered_setups", "maximum_concurrent_risk_percent", "average_holding_minutes", "average_time_to_entry_minutes", "turnover_notional_usd")
    assert all(key in report["signal_flow"] for key in required)
    assert report["disclaimer"].startswith("Historical simulation only.")