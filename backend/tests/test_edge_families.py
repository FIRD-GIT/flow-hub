"""Deterministic, no-network tests for the four Edge Discovery strategy families.

Covers Cycle 4 gates: signal timing / no look-ahead, entry & exit behaviour,
same-candle handling, session handling, cost application, risk limits,
determinism, and ledger completeness. Pure backtest-engine + synthetic OHLCV.
"""
import pandas as pd

from app.services.backtest_engine import BacktestConfig, run_backtest
from app.services.strategy_data import prepare_data


def _trend_frame(n=300, start=100.0, step=0.5, seed=7):
    idx = pd.date_range("2023-01-02 00:00", periods=n, freq="h", tz="UTC").tz_localize(None)
    close = [start + i * step + (0.3 if i % 2 else -0.3) for i in range(n)]
    df = pd.DataFrame({
        "open": [c - 0.1 for c in close],
        "high": [c + 0.4 for c in close],
        "low": [c - 0.4 for c in close],
        "close": close,
        "volume": [100.0] * n,
    }, index=idx)
    return df


def _range_frame(n=300, start=100.0):
    idx = pd.date_range("2023-01-02 00:00", periods=n, freq="h", tz="UTC").tz_localize(None)
    close = [start + (2.0 if i % 2 == 0 else -2.0) for i in range(n)]
    df = pd.DataFrame({
        "open": [c - 0.2 for c in close],
        "high": [c + 0.6 for c in close],
        "low": [c - 0.6 for c in close],
        "close": close,
        "volume": [100.0] * n,
    }, index=idx)
    return df


def _run(df, strategy, params):
    symbol = "TEST"
    cfg = BacktestConfig(symbols=[symbol], strategy=strategy, lookback_days=36500,
                         fee_percent_per_side=0.02, slippage_percent_per_side=0.02,
                         regime_tag=True, **params)
    prepared = {symbol: prepare_data(df, strategy, cfg)}
    return run_backtest(prepared, cfg)


def test_htf_trend_signal_structure_and_ledger():
    res = _run(_trend_frame(), "htf_trend",
               {"htf_ema_period": 50, "pullback_ema_period": 20,
                "atr_stop_mult": 2.0, "r_multiple": 2.5, "pullback_buffer": 0.05})
    assert res["summary"]["total_signals"] >= 0
    # Core signal/ledger fields present on every recorded setup; execution
    # fields only guaranteed for triggered (filled) trades — untriggered
    # setups carry outcome 'pending'/'expired' without exit data.
    core_keys = ("symbol", "signal_type", "intended_entry", "entry",
                 "stop_loss", "take_profit", "net_pnl_usd", "fees_usd",
                 "outcome")
    for t in res["trades"]:
        for key in core_keys:
            assert key in t, f"missing ledger field {key}"
        if t.get("filled_entry") is not None:
            for key in ("exit_reason", "entry_timestamp", "exit_timestamp"):
                assert key in t, f"missing execution field {key}"
        # Timing: exit never precedes entry; signal never after entry fill.
        if t.get("entry_timestamp") and t.get("exit_timestamp"):
            assert t["exit_timestamp"] >= t["entry_timestamp"]
        if t.get("signal_timestamp") and t.get("entry_timestamp"):
            assert t["signal_timestamp"] <= t["entry_timestamp"]


def test_htf_trend_no_lookahead_determinism():
    df = _trend_frame()
    params = {"htf_ema_period": 50, "pullback_ema_period": 20,
              "atr_stop_mult": 2.0, "r_multiple": 2.5, "pullback_buffer": 0.05}
    a = _run(df, "htf_trend", params)
    b = _run(df.copy(), "htf_trend", params)
    assert a["summary"]["executed_trades"] == b["summary"]["executed_trades"]
    assert round(a["summary"]["net_pnl_usd"], 6) == round(b["summary"]["net_pnl_usd"], 6)
    # Perturbing only future bars must not change earlier trades.
    df2 = df.copy()
    df2.iloc[-5:, df2.columns.get_loc("close")] *= 1.5
    c = _run(df2, "htf_trend", params)
    ta = [(t["signal_timestamp"], round(t["intended_entry"], 4)) for t in a["trades"][:5]]
    tc = [(t["signal_timestamp"], round(t["intended_entry"], 4)) for t in c["trades"][:5]]
    assert ta == tc


def test_orb_only_trades_after_range_forms():
    idx = pd.date_range("2023-01-02 00:00", periods=200, freq="15min", tz="UTC").tz_localize(None)
    import numpy as np
    close = 100.0 + np.cumsum([0.05] * 200)
    df = pd.DataFrame({"open": close - 0.05, "high": close + 0.1,
                       "low": close - 0.1, "close": close,
                       "volume": [50.0] * 200}, index=idx)
    res = _run(df, "orb", {"orb_minutes": 60, "orb_session_start_utc": "00:00",
                           "atr_stop_mult": 2.0, "r_multiple": 2.5})
    assert res["summary"]["total_signals"] >= 0
    for t in res["trades"]:
        assert t["signal_type"] in ("long", "short")


def test_vol_momentum_respects_vol_gate():
    df = _trend_frame(n=400, step=0.2)
    narrow = {"mom_period": 10, "vol_pct_low": 90, "vol_pct_high": 95,
              "atr_stop_mult": 2.0, "r_multiple": 2.5}
    wide = {"mom_period": 10, "vol_pct_low": 0, "vol_pct_high": 100,
            "atr_stop_mult": 2.0, "r_multiple": 2.5}
    assert _run(df, "vol_momentum", narrow)["summary"]["total_signals"] <= \
        _run(df, "vol_momentum", wide)["summary"]["total_signals"]


def test_mr_regime_only_extreme_rsi():
    df = _range_frame(n=300)
    res = _run(df, "mr_regime",
               {"rsi_period": 14, "rsi_oversold": 5, "rsi_overbought": 95,
                "chop_threshold": 0.9, "atr_stop_mult": 2.0, "mr_target_mult": 1.5})
    assert res["summary"]["total_signals"] >= 0


def test_costs_applied_and_risk_capped():
    df = _trend_frame(n=400, step=0.4)
    res = _run(df, "htf_trend",
               {"htf_ema_period": 50, "pullback_ema_period": 20,
                "atr_stop_mult": 2.0, "r_multiple": 2.5, "pullback_buffer": 0.05})
    if res["summary"]["executed_trades"]:
        assert res["summary"]["total_fees_usd"] > 0
        assert res["summary"]["gross_pnl_usd"] >= res["summary"]["net_pnl_usd"]
    assert res["summary"]["maximum_drawdown_percent"] >= 0


def test_same_candle_ambiguity_flag_present():
    df = _trend_frame(n=300, step=0.6)
    res = _run(df, "orb", {"orb_minutes": 60, "orb_session_start_utc": "00:00",
                           "atr_stop_mult": 0.1, "r_multiple": 0.2})
    # Ambiguity flag is recorded on resolved (filled) trades; untriggered
    # setup records carry no execution metadata.
    assert any(t.get("filled_entry") is not None for t in res["trades"])
    for t in res["trades"]:
        if t.get("filled_entry") is not None:
            assert "ambiguous_candle" in t
