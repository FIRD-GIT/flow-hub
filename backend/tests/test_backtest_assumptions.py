"""Stage 1 execution-assumption flag tests.

Same-candle ambiguity handling is now configurable instead of hardcoded.
All scenarios use deterministic synthetic candles and a monkeypatched
candidate generator - no external data, no live anything.
"""
from datetime import timedelta

from app.services.backtest_engine import run_backtest

from tests.test_backtest_engine import BASE, cfg, frame, patch_candidates, rows

SIGNAL_AT = BASE + timedelta(minutes=15 * 25)
# Entry candle (26) touches BOTH take-profit (110) and stop-loss (95): the
# ambiguous case. Candle (27) touches only the take-profit, so that the
# same-candle-disabled path still resolves on the next candle.
AMBIGUOUS_CANDLE = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
TP_ONLY_CANDLE = {"open": 100, "high": 111, "low": 99, "close": 100, "volume": 1}


def ambiguous_data():
    data = rows()
    data[26] = dict(AMBIGUOUS_CANDLE)
    data[27] = dict(TP_ONLY_CANDLE)
    return data


def test_same_candle_tp_sl_rule_won(monkeypatch):
    patch_candidates(monkeypatch, {"BTCUSD": {SIGNAL_AT: "long"}})
    data = ambiguous_data()
    pessimistic = run_backtest(
        {"BTCUSD": frame(data)},
        cfg(allow_same_candle_entry_exit=True, same_candle_tp_sl_rule="lost"),
    )
    optimistic = run_backtest(
        {"BTCUSD": frame(data)},
        cfg(allow_same_candle_entry_exit=True, same_candle_tp_sl_rule="won"),
    )
    fallback = run_backtest(
        {"BTCUSD": frame(data)},
        cfg(allow_same_candle_entry_exit=True, same_candle_tp_sl_rule="partial"),
    )
    lost_trade = next(t for t in pessimistic["trades"] if t["ambiguous_candle"])
    won_trade = next(t for t in optimistic["trades"] if t["ambiguous_candle"])
    partial_trade = next(t for t in fallback["trades"] if t["ambiguous_candle"])

    assert lost_trade["outcome"] == "lost"
    assert partial_trade["outcome"] == "lost"  # "partial" falls back to "lost" for now
    assert won_trade["outcome"] == "won"
    # "won" assumes the target filled first: exit at TP, positive net PnL,
    # while the conservative rule exits at the stop with negative net PnL.
    assert won_trade["intended_exit"] == 110.0
    assert won_trade["net_pnl_usd"] > 0.0
    assert lost_trade["net_pnl_usd"] < 0.0
    assert pessimistic["summary"]["won_trades"] == 0
    assert optimistic["summary"]["won_trades"] == 1
    # Ambiguous-candle accounting stays attached to the trade in both modes.
    assert pessimistic["signal_flow"]["ambiguous_candle_losses"] == 1
    assert optimistic["signal_flow"]["ambiguous_candle_losses"] == 1


def test_allow_same_candle_entry_exit_true(monkeypatch):
    patch_candidates(monkeypatch, {"BTCUSD": {SIGNAL_AT: "long"}})
    data = ambiguous_data()
    blocked = run_backtest({"BTCUSD": frame(data)}, cfg())  # default: False
    allowed = run_backtest({"BTCUSD": frame(data)}, cfg(allow_same_candle_entry_exit=True))

    blocked_trade = next(t for t in blocked["trades"] if t["filled_entry"] is not None)
    allowed_trade = next(t for t in allowed["trades"] if t["filled_entry"] is not None)

    # False (default): the exit is prevented on the entry candle, so the
    # position resolves on the NEXT candle via the take-profit only - a clean
    # win, and no same-candle ambiguity is recorded.
    assert blocked_trade["entry_timestamp"] != blocked_trade["exit_timestamp"]
    assert blocked_trade["ambiguous_candle"] is False
    assert blocked_trade["outcome"] == "won"
    assert blocked["signal_flow"]["ambiguous_candle_losses"] == 0

    # True: entry and exit share the entry candle, both TP and SL are inside
    # its range, and the ambiguous rule applies (conservative "lost").
    assert allowed_trade["entry_timestamp"] == allowed_trade["exit_timestamp"]
    assert allowed_trade["ambiguous_candle"] is True
    assert allowed_trade["outcome"] == "lost"
    assert allowed["signal_flow"]["ambiguous_candle_losses"] == 1


def test_slippage_model_volatility_scaled_is_refused():
    import pytest

    from app.services.backtest_engine import BacktestConfig

    config = BacktestConfig(
        symbols=["BTCUSD"], lookback_days=1, slippage_model="volatility_scaled"
    )
    with pytest.raises(NotImplementedError, match="only 'fixed_bps' is supported"):
        run_backtest({"BTCUSD": frame(rows())}, config)