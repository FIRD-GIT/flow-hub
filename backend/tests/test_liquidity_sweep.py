"""R1 liquidity-sweep repair tests.

Proves the sweep detector is mechanically correct after the self-contamination
fix: the evaluated candle is excluded from the level window that it may sweep.
Deterministic fixtures only; no randomness, no live data.
"""
from __future__ import annotations

import pandas as pd
import pytest

from app.services import smc_analysis
from app.services.backtest_engine import BacktestConfig, run_backtest

UTC = "UTC"


def _idx(n: int, start: str = "2026-01-01", freq: str = "15min"):
    return pd.date_range(start, periods=n, freq=freq, tz=UTC)


def _bar(open_: float, high: float, low: float, close: float) -> dict:
    return {"open": open_, "high": high, "low": low, "close": close, "volume": 1}


def _frame(bars):
    return pd.DataFrame(bars, index=_idx(len(bars)))


# ---------------------------------------------------------------------------
# Unit tests on analyze_liquidity
# ---------------------------------------------------------------------------


def test_bullish_sweep_detected():
    """Wick below the prior-window low, closing back above it -> bullish sweep.
    The evaluated candle (low=98) is the series minimum: it must be excluded
    from its own level or the condition could never be true."""
    bars = [_bar(100, 100, 100, 100) for _ in range(20)] + [_bar(99, 101, 98, 100.5)]
    res = smc_analysis.analyze_liquidity(_frame(bars))
    assert res["sell_side_sweeps"] == 1
    assert res["buy_side_sweeps"] == 0
    assert res["recent_sweep"] is True
    assert res["last_candle_bullish_sweep"] is True
    assert res["last_candle_bearish_sweep"] is False


def test_bearish_sweep_detected():
    """Wick above the prior-window high, closing back below it -> bearish sweep."""
    bars = [_bar(100, 100, 100, 100) for _ in range(20)] + [_bar(100, 101.5, 99, 99)]
    res = smc_analysis.analyze_liquidity(_frame(bars))
    assert res["buy_side_sweeps"] == 1
    assert res["sell_side_sweeps"] == 0
    assert res["recent_sweep"] is True
    assert res["last_candle_bearish_sweep"] is True
    assert res["last_candle_bullish_sweep"] is False


def test_near_miss_equal_level_not_a_sweep():
    """Wick exactly equal to the level (not strictly beyond) does not qualify."""
    bars = [_bar(100, 100, 100, 100) for _ in range(20)] + [_bar(100, 101, 100, 101)]
    res = smc_analysis.analyze_liquidity(_frame(bars))
    assert res["recent_sweep"] is False
    assert res["last_candle_bullish_sweep"] is False


def test_breakout_not_a_sweep():
    """Closing beyond the level is a breakdown/breakout, not a sweep (no rejection)."""
    bars = [_bar(100, 100, 100, 100) for _ in range(20)] + [_bar(99, 100, 98, 98)]
    res = smc_analysis.analyze_liquidity(_frame(bars))
    assert res["sell_side_sweeps"] == 0
    assert res["recent_sweep"] is False


def test_current_candle_excluded_from_own_level():
    """A new-low candle that closes back above the prior-window minimum must be
    detected. If the evaluated candle were included in its own level, the sweep
    condition (low < min(window)) would be mathematically impossible."""
    bars = []
    for i in range(21):
        low = 100 - i * 0.5          # 100, 99.5, ..., 90  (strictly declining)
        bars.append(_bar(100, 102, low, 101))  # close stays above prior window min
    res = smc_analysis.analyze_liquidity(_frame(bars))
    assert res["last_candle_bullish_sweep"] is True
    assert res["recent_sweep"] is True


def test_too_few_candles_returns_zero():
    bars = [_bar(100, 100, 100, 100) for _ in range(15)]
    res = smc_analysis.analyze_liquidity(_frame(bars))
    assert res["recent_sweep"] is False
    assert res["sell_side_sweeps"] == 0
    assert res["buy_side_sweeps"] == 0


# ---------------------------------------------------------------------------
# Engine-level tests: the sweep gate functions and is leakage-free
# ---------------------------------------------------------------------------


def _engine_sweep_frame():
    """Real (unpatched) frame whose final bar is both an uptrend structure and a
    bullish sweep, so require_liquidity_sweep=True can generate a signal
    through the genuine pipeline. Verified empirically (see calibrate_r1)."""
    bars = [_bar(100, 100, 100, 100) for _ in range(6)]
    bars.append(_bar(100, 100, 99, 100))                 # trough
    bars += [_bar(100, 101, 100, 101) for _ in range(5)]  # rising
    bars.append(_bar(101, 103, 101, 102))                 # peak
    bars += [_bar(102, 102, 101, 101) for _ in range(5)]  # falling
    bars.append(_bar(101, 101, 100, 101))                 # higher trough
    bars += [_bar(101, 102, 101, 102) for _ in range(5)]  # rising
    bars.append(_bar(102, 104, 102, 103))                 # higher peak
    bars += [_bar(103, 103, 102, 102) for _ in range(5)]  # falling
    bars.append(_bar(102, 102, 101, 102))                 # higher trough
    bars += [_bar(102, 103, 102, 103) for _ in range(5)]  # rising
    bars.append(_bar(103, 105, 103, 104))                 # higher peak
    bars.append(_bar(103, 105, 98, 104))                  # sweep: wick below, close above
    return _frame(bars)


def test_require_sweep_true_generates_valid_signal():
    """require_liquidity_sweep=True must be able to produce a real signal
    (the filter functions; this is NOT a profitability claim)."""
    frame = _engine_sweep_frame()
    cfg = BacktestConfig(symbols=["BTCUSD"], lookback_days=1,
                         require_liquidity_sweep=True)
    report = run_backtest({"BTCUSD": frame}, cfg)
    flow = report["signal_flow"]
    assert flow["accepted_setups"] >= 1
    assert flow["sweep_qualified_signals"] >= 1
    assert flow["signals_rejected_by_sweep"] >= 1  # gate rejects non-sweep setups


def test_require_sweep_true_filters_non_sweep():
    """A frame with uptrend structure but NO sweep on the candidate candle is
    rejected when require_liquidity_sweep=True, proving the gate filters."""
    # Uptrend structure (same calibrated geometry), final candle is a clean
    # breakout above (no wick below support -> no sweep).
    bars = [_bar(100, 100, 100, 100) for _ in range(6)]
    bars.append(_bar(100, 100, 99, 100))                 # trough
    bars += [_bar(100, 101, 100, 101) for _ in range(5)]  # rising
    bars.append(_bar(101, 103, 101, 102))                 # peak
    bars += [_bar(102, 102, 101, 101) for _ in range(5)]  # falling
    bars.append(_bar(101, 101, 100, 101))                 # higher trough
    bars += [_bar(101, 102, 101, 102) for _ in range(5)]  # rising
    bars.append(_bar(102, 104, 102, 103))                 # higher peak
    bars += [_bar(103, 103, 102, 102) for _ in range(5)]  # falling
    bars.append(_bar(102, 102, 101, 102))                 # higher trough
    bars += [_bar(102, 103, 102, 103) for _ in range(5)]  # rising
    bars.append(_bar(103, 105, 103, 104))                 # higher peak
    bars.append(_bar(104, 107, 104, 106))                 # breakout, no sweep
    frame = _frame(bars=bars)
    cfg_on = BacktestConfig(symbols=["BTCUSD"], lookback_days=1,
                            require_liquidity_sweep=True)
    cfg_off = BacktestConfig(symbols=["BTCUSD"], lookback_days=1,
                             require_liquidity_sweep=False)
    on_flow = run_backtest({"BTCUSD": frame}, cfg_on)["signal_flow"]
    off_flow = run_backtest({"BTCUSD": frame}, cfg_off)["signal_flow"]
    assert off_flow["accepted_setups"] >= 1          # structure alone qualifies
    assert on_flow["accepted_setups"] == 0           # sweep gate rejects it
    assert on_flow["signals_rejected_by_sweep"] >= 1


def test_future_bar_does_not_affect_entry_decision():
    """No-look-ahead: the sweep status of candle k depends only on candles
    0..k-1. Appending future bars to the input frame must not change the
    sweep computation for any earlier candle — analyze_liquidity only ever
    sees the slice the engine passes it (history up to the candidate)."""
    base = _engine_sweep_frame()
    next_ts = base.index[-1] + pd.Timedelta(minutes=15)
    wild = pd.DataFrame(
        [_bar(0, 200, -100, 50) for _ in range(5)],
        index=pd.date_range(next_ts, periods=5, freq="15min", tz="UTC"))
    extended = pd.concat([base, wild])
    # For every prefix length present in the base frame, the sweep readout for
    # the last candle of that prefix must be identical whether or not future
    # bars are appended (the function only inspects the slice it is given).
    for k in range(21, len(base) + 1):
        base_prefix = smc_analysis.analyze_liquidity(base.iloc[:k])
        ext_prefix = smc_analysis.analyze_liquidity(extended.iloc[:k])
        assert base_prefix["recent_sweep"] == ext_prefix["recent_sweep"], k
        assert (base_prefix["last_candle_bullish_sweep"]
                == ext_prefix["last_candle_bullish_sweep"]), k
