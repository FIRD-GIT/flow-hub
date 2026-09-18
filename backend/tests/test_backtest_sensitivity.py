"""Stage 2 parameter-sensitivity tests.

Monotonicity of net PnL in fees and slippage on a deterministic 22-trade
fixture (11 winners via take-profit, 11 losers via stop-loss). The fixture is
synthetic so runs stay offline, fast and exactly reproducible; the cost
mechanics exercised (adverse fixed_bps fills + per-side notional fees) are
identical to those applied to real market data by the engine.

bps mapping: engine params are percent-per-side; 0.05% == 5 bps.
"""
from datetime import timedelta

import pytest

from app.services.backtest_engine import run_backtest
from tests.test_backtest_engine import BASE, cfg, frame, patch_candidates, rows

CYCLES = 22
SIGNAL_INDICES = [25 + 3 * k for k in range(CYCLES)]  # last exit lands on candle 90


def fixture_data():
    """95 candles: flat 99-101 range, every 3rd candle (from 25) signals long
    (entry 100, SL 95, TP 110); the candle two after each signal touches only
    the take-profit (even cycles -> won) or only the stop (odd cycles -> lost)."""
    data = rows(95)
    for k, s in enumerate(SIGNAL_INDICES):
        if k % 2 == 0:  # take-profit only -> won
            data[s + 2] = {"open": 100, "high": 111, "low": 99, "close": 100, "volume": 1}
        else:  # stop-loss only -> lost
            data[s + 2] = {"open": 100, "high": 101, "low": 94, "close": 100, "volume": 1}
    return data


def run_with(monkeypatch, **overrides):
    plans = {BASE + timedelta(minutes=15 * s): "long" for s in SIGNAL_INDICES}
    patch_candidates(monkeypatch, {"BTCUSD": plans})
    return run_backtest({"BTCUSD": frame(fixture_data())}, cfg(**overrides))


@pytest.mark.parametrize("slippage_percent", [0.0, 0.05, 0.10, 0.20])
def test_trade_count_stable_across_slippage(monkeypatch, slippage_percent):
    """Cost parameters must not change which trades execute."""
    report = run_with(monkeypatch, slippage_percent_per_side=slippage_percent)
    assert report["summary"]["executed_trades"] == CYCLES


def test_higher_slippage_reduces_pnl(monkeypatch):
    pnls = [
        run_with(monkeypatch, slippage_percent_per_side=p)["summary"]["net_pnl_usd"]
        for p in (0.0, 0.05, 0.10, 0.20)  # 0 / 5 / 10 / 20 bps per side
    ]
    for lower, higher in zip(pnls, pnls[1:]):
        assert higher <= lower + 1e-6  # non-increasing (small float tolerance)
    assert pnls[-1] < pnls[0]  # material decrease, not a flat artifact


def test_higher_fees_reduces_pnl(monkeypatch):
    pnls = [
        run_with(monkeypatch, fee_percent_per_side=p)["summary"]["net_pnl_usd"]
        for p in (0.0, 0.05, 0.10, 0.20)  # 0 / 5 / 10 / 20 bps per side
    ]
    for lower, higher in zip(pnls, pnls[1:]):
        assert higher <= lower + 1e-6
    assert pnls[-1] < pnls[0]


def test_tighter_risk_reduces_exposure(monkeypatch):
    base = run_with(monkeypatch)  # risk_per_trade_percent=0.5 (default)
    tight = run_with(monkeypatch, risk_per_trade_percent=0.25)
    b, t = base["summary"], tight["summary"]
    # Same trades, half the size: same count, proportionally smaller PnL
    # (still positive on this fixture) and smaller maximum drawdown.
    assert b["executed_trades"] == t["executed_trades"] == CYCLES
    assert 0.0 < t["net_pnl_usd"] < b["net_pnl_usd"]
    assert t["maximum_drawdown_percent"] <= b["maximum_drawdown_percent"]
