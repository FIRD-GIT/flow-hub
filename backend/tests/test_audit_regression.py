"""Regression tests for audit correctness - part 1: helpers."""
import numpy as np
import pandas as pd

from app.services.audit import AuditedTrade, InstrumentSpec
from app.services.cost_model import get_cost_model
from app.services.position_sizing import PositionSizer
from app.services.research_strategies import generate_multi_speed_trend_signal


# Generate data ONCE at module level for determinism
def _make_df(n=300, seed=7):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2023-01-01", periods=n, freq="1h")
    trend = np.cumsum(rng.normal(0.3, 1.5, n))
    close = 40000 + trend * 10
    opens = close + rng.uniform(-5, 5, n)
    highs = np.maximum(opens, close) + rng.uniform(5, 15, n)
    lows = np.minimum(opens, close) - rng.uniform(5, 15, n)
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": close,
                         "volume": rng.uniform(50, 200, n)}, index=idx)


# Pre-generated deterministic datasets
_DF_CACHE = {}


def make_df(n=300, seed=7):
    key = (n, seed)
    if key not in _DF_CACHE:
        _DF_CACHE[key] = _make_df(n, seed)
    return _DF_CACHE[key].copy()


class Cfg:
    htf_ema_period = 80; stf_fast_ema = 20; stf_slow_ema = 40
    atr_period = 14; atr_stop_mult = 2.0; r_multiple = 2.5
    signal_mode = "ema_cross"; warmup_bars = 50; time_exit_bars = 0
    same_candle_tp_sl_rule = "lost"


def run_audit_backtest(df, risk_pct=1.0):
    spec = InstrumentSpec.us30()
    cm = get_cost_model("US30", scenario="base")
    sizer = PositionSizer(point_value=spec.point_value, risk_per_trade_percent=risk_pct)
    trades = []
    equity = 10000.0
    position = None
    tid = 0
    for i in range(50, len(df)):
        bar = df.iloc[i]
        ts = df.index[i]
        history = df.iloc[:i]
        if position is not None:
            d = position["direction"]
            sl, tp = position["stop_loss"], position["take_profit"]
            if d == "long":
                sl_t, tp_t = bar["low"] <= sl, bar["high"] >= tp
            else:
                sl_t, tp_t = bar["high"] >= sl, bar["low"] <= tp
            er, ep = None, 0.0
            if sl_t and tp_t:
                ep, er = sl, "sl"
            elif sl_t:
                ep, er = sl, "sl"
            elif tp_t:
                ep, er = tp, "tp"
            if er:
                tid += 1
                ae = cm.adverse_exit_fill(ep, d)
                gpt = (ae - position["entry_price"]) if d == "long" else (position["entry_price"] - ae)
                sc = 2 * cm.spread_points_per_side() * position["size"] * spec.point_value
                slc = 2 * cm.slippage_points_per_side() * position["size"] * spec.point_value
                cc = 2 * (spec.commission_percent / 100) * position["entry_price"] * position["size"]
                total = sc + slc + cc
                gross = gpt * position["size"] * spec.point_value
                net = gross - total
                sd = abs(position["entry_price"] - position["stop_loss"])
                eq_entry = equity
                equity += net
                trades.append(AuditedTrade(
                    trade_id=tid, signal_timestamp=None, entry_timestamp=position["entry_timestamp"],
                    exit_timestamp=ts, direction=d, signal_entry=0, filled_entry=position["entry_price"],
                    stop_loss=sl, take_profit=tp, exit_price=ae, exit_reason=er,
                    equity_at_entry=eq_entry, stop_distance_price=sd,
                    atr_value=position.get("atr_value", 0), configured_risk_pct=risk_pct,
                    intended_dollar_risk=eq_entry * risk_pct / 100,
                    raw_size=(eq_entry * risk_pct / 100) / (sd * spec.point_value) if sd > 0 else 0,
                    rounded_size=position["size"],
                    actual_stop_risk_dollars=position["size"] * sd * spec.point_value,
                    actual_risk_pct=position["size"] * sd * spec.point_value / eq_entry * 100 if eq_entry > 0 else 0,
                    spread_cost=sc, slippage_cost=slc, commission_cost=cc, financing_cost=0.0,
                    gross_pnl=gross, net_pnl=net, equity_after_exit=equity))
                position = None
        sig = generate_multi_speed_trend_signal("US30", history, ts, Cfg())
        if sig and position is None:
            ep = sig["entry"]
            sl = sig["stop_loss"]
            sd = abs(ep - sl)
            if cm.is_cost_efficient(sd, threshold=0.5):
                sr = sizer.size_trade(equity, sd)
                if not sr.rejected and i + 1 < len(df):
                    filled = float(df.iloc[i + 1]["open"])
                    position = {"direction": sig["signal_type"], "entry_price": filled,
                        "stop_loss": sl, "take_profit": sig["take_profit"],
                        "size": sr.size, "signal_entry": ep,
                        "entry_timestamp": df.index[i + 1], "atr_value": sig.get("atr_value", 0)}
    return trades, equity
