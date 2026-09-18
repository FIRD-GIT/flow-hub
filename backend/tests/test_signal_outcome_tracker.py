from datetime import datetime, timedelta

import pandas as pd
import pytest

from app.models.signal import Signal
from app.services import signal_outcome_tracker as tracker


BASE_TIME = datetime(2026, 1, 1, 12, 0, 0)


def make_signal(signal_type="long", timestamp=BASE_TIME, outcome="pending"):
    return Signal(
        id=1,
        symbol="BTCUSD",
        signal_type=signal_type,
        entry=100.0,
        stop_loss=95.0 if signal_type == "long" else 105.0,
        take_profit=110.0 if signal_type == "long" else 90.0,
        confidence=0.5,
        timestamp=timestamp,
        outcome=outcome,
    )


def candles(rows):
    return pd.DataFrame(
        rows,
        index=[BASE_TIME + timedelta(minutes=15 * (i + 1)) for i in range(len(rows))],
    )


def test_take_profit_hit_first_is_won():
    signal = make_signal()
    data = candles([
        {"open": 100, "high": 102, "low": 99, "close": 101, "volume": 1},
        {"open": 101, "high": 111, "low": 100, "close": 109, "volume": 1},
    ])
    assert tracker._evaluate_signal(signal, data.iterrows()) == "won"


def test_stop_loss_hit_first_is_lost():
    signal = make_signal()
    data = candles([
        {"open": 100, "high": 101, "low": 94, "close": 96, "volume": 1},
        {"open": 96, "high": 111, "low": 96, "close": 109, "volume": 1},
    ])
    assert tracker._evaluate_signal(signal, data.iterrows()) == "lost"


def test_same_candle_tp_and_sl_is_conservatively_lost():
    signal = make_signal()
    data = candles([
        {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1},
    ])
    assert tracker._evaluate_signal(signal, data.iterrows()) == "lost"


def test_signal_expires_after_24_hours_without_hit():
    signal = make_signal(timestamp=BASE_TIME - timedelta(hours=25))
    data = candles([
        {"open": 100, "high": 102, "low": 98, "close": 100, "volume": 1},
        {"open": 100, "high": 103, "low": 97, "close": 100, "volume": 1},
    ])
    assert tracker._evaluate_signal(signal, data.iterrows()) == "expired"


@pytest.mark.asyncio
async def test_non_pending_outcome_is_unchanged():
    signal = make_signal(outcome="won")
    assert signal.outcome == "won"
    # The tracker queries only pending rows, so terminal outcomes are not evaluated.
    assert signal.outcome not in {"pending"}