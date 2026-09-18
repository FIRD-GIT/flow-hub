"""
Drawdown and sizing audit for FLOW research pipeline.
DO NOT optimise strategies. Only audit and report.
"""
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.services.cost_model import CostModel, get_cost_model
from app.services.position_sizing import PositionSizer
from app.services.data_splitter import split_chronological
from app.services.research_strategies import (
    generate_multi_speed_trend_signal,
    generate_atr_breakout_signal,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
US30_CSV = PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv"


def load_us30():
    df = pd.read_csv(US30_CSV, index_col=0, parse_dates=True)
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna()


# Explicit instrument specification
POINT_VALUE = 5.0       # $ per index point for US30
MIN_LOT = 0.1
MAX_LOT = 100.0
LOT_STEP = 0.1
SPREAD_POINTS = 2.0     # half-spread per side
SLIPPAGE_POINTS = 1.0   # per side
COMMISION_PER_LOT = 0.0
COMMISSION_PERCENT = 0.02  # per side
OVERNIGHT_BPS = 5.0


@dataclass
class AuditedTrade:
    trade_id: int
    signal_timestamp: Any
    entry_timestamp: Any
    exit_timestamp: Any
    direction: str
    signal_entry: float
    filled_entry: float
    stop_loss: float
    take_profit: float
    exit_price: float
    exit_reason: str
    equity_before: float
    stop_distance_price: float
    atr_value: float
    configured_risk_pct: float
    intended_dollar_risk: float
    raw_size: float
    rounded_size: float
    actual_stop_risk_dollars: float
    actual_risk_pct: float
    spread_cost: float
    slippage_cost: float
    commission_cost: float
    gross_pnl: float
    net_pnl: float
    equity_after: float


def _check_entry_fill(signal, bar):
    return float(bar["open"])


def _check_exit(position, bar, bar_index, config):
    direction = position["direction"]
    sl = position["stop_loss"]
    tp = position["take_profit"]
    time_exit = int(getattr(config, "time_exit_bars", 0))
    if time_exit > 0 and (bar_index - position["entry_bar_index"]) >= time_exit:
        return float(bar["close"]), "time_exit"
    if direction == "long":
        sl_touched = bar["low"] <= sl
        tp_touched = bar["high"] >= tp
    else:
        sl_touched = bar["high"] >= sl
        tp_touched = bar["low"] <= tp
    if sl_touched and tp_touched:
        rule = getattr(config, "same_candle_tp_sl_rule", "lost")
        return (sl, "sl") if rule == "lost" else (tp, "tp")
    elif sl_touched:
        return sl, "sl"
    elif tp_touched:
        return tp, "tp"
    return 0.0, None


def _close_position(position, exit_price, reason, cost_model, exit_timestamp):
    direction = position["direction"]
    entry_price = position["entry_price"]
    size = position["size"]
    adverse_exit = cost_model.adverse_exit_fill(exit_price, direction)
    if direction == "long":
        gross_pnl_points = adverse_exit - entry_price
    else:
        gross_pnl_points = entry_price - adverse_exit
    spread_cost = 2 * cost_model.spread_points_per_side() * size * POINT_VALUE
    slippage_cost = 2 * cost_model.slippage_points_per_side() * size * POINT_VALUE
    commission_cost = 2 * (COMMISSION_PERCENT / 100.0) * entry_price * size
    total_cost = spread_cost + slippage_cost + commission_cost
    gross_pnl = gross_pnl_points * size * POINT_VALUE
    net_pnl = gross_pnl - total_cost
    return {
        "direction": direction, "entry_price": entry_price,
        "exit_price": adverse_exit, "entry_timestamp": position["entry_timestamp"],
        "exit_timestamp": exit_timestamp, "size": size, "exit_reason": reason,
        "gross_pnl_usd": round(gross_pnl, 6), "net_pnl_usd": round(net_pnl, 6),
        "spread_cost": round(spread_cost, 6), "slippage_cost": round(slippage_cost, 6),
        "commission_cost": round(commission_cost, 6), "total_cost": round(total_cost, 6),
        "outcome": "won" if net_pnl > 0 else "lost",
    }


def _drawdown_from_trades(pnls, initial_equity):
    equity = initial_equity
    peak = equity
    max_dd = 0.0
    for pnl in pnls:
        equity += pnl
        peak = max(peak, equity)
        dd = (peak - equity) / peak * 100.0 if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
    return round(max_dd, 4)


def run_audit(df, generator_fn, config,
              initial_equity=10000.0, risk_pct=1.0, max_total_risk_pct=3.0,
              use_fixed_unit=False, fixed_size=1.0):
    cost_model = get_cost_model("US30", scenario="base")
    sizer = PositionSizer(point_value=POINT_VALUE, min_lot=MIN_LOT, max_lot=MAX_LOT,
        lot_step=LOT_STEP, risk_per_trade_percent=risk_pct, fixed_unit_mode=use_fixed_unit)
    trades = []
    warmup = int(getattr(config, "warmup_bars", 50))
    equity = initial_equity
    position = None
    tid = 0

    for i in range(warmup, len(df)):
        bar = df.iloc[i]
        ts = df.index[i]
        history = df.iloc[:i]
        if position is not None:
            ep, er = _check_exit(position, bar, i, config)
            if er is not None:
                tid += 1
                t = _close_position(position, ep, er, cost_model, ts)
                sd = abs(position["entry_price"] - position["stop_loss"])
                intended = equity * risk_pct / 100.0
                raw = intended / (sd * POINT_VALUE) if sd > 0 else 0
                a_risk = position["size"] * sd * POINT_VALUE
                a_pct = a_risk / equity * 100.0 if equity > 0 else 0
                trades.append(AuditedTrade(
                    trade_id=tid, signal_timestamp=position.get("signal_timestamp"),
                    entry_timestamp=position["entry_timestamp"], exit_timestamp=ts,
                    direction=position["direction"],
                    signal_entry=position.get("signal_entry", position["entry_price"]),
                    filled_entry=position["entry_price"], stop_loss=position["stop_loss"],
                    take_profit=position["take_profit"], exit_price=t["exit_price"],
                    exit_reason=er, equity_before=equity, stop_distance_price=sd,
                    atr_value=position.get("atr_value", 0.0), configured_risk_pct=risk_pct,
                    intended_dollar_risk=intended, raw_size=raw,
                    rounded_size=position["size"], actual_stop_risk_dollars=a_risk,
                    actual_risk_pct=a_pct, spread_cost=t["spread_cost"],
                    slippage_cost=t["slippage_cost"], commission_cost=t["commission_cost"],
                    gross_pnl=t["gross_pnl_usd"], net_pnl=t["net_pnl_usd"],
                    equity_after=equity + t["net_pnl_usd"]))
                equity += t["net_pnl_usd"]
                position = None
        sig = generator_fn("US30", history, ts, config)
        if sig is not None:
            ep = sig["entry"]
            sl = sig["stop_loss"]
            sd = abs(ep - sl)
            if not cost_model.is_cost_efficient(sd, threshold=0.5):
                continue
            sr = sizer.size_trade(equity, sd)
            if not sr.rejected and i + 1 < len(df):
                filled = _check_entry_fill(sig, df.iloc[i + 1])
                if filled is not None:
                    position = {"direction": sig["signal_type"], "entry_price": filled,
                        "stop_loss": sl, "take_profit": sig["take_profit"],
                        "entry_bar_index": i + 1, "size": sr.size,
                        "signal_timestamp": ts, "signal_entry": ep,
                        "entry_timestamp": df.index[i + 1], "stop_distance": sd,
                        "atr_value": sig.get("atr_value", 0.0)}
    if position is not None:
        last = df.iloc[-1]
        ep = cost_model.adverse_exit_fill(float(last["close"]), position["direction"])
        t = _close_position(position, ep, "end_of_data", cost_model, df.index[-1])
        tid += 1
        sd = abs(position["entry_price"] - position["stop_loss"])
        intended = equity * risk_pct / 100.0
        raw = intended / (sd * POINT_VALUE) if sd > 0 else 0
        a_risk = position["size"] * sd * POINT_VALUE
        a_pct = a_risk / equity * 100.0 if equity > 0 else 0
        trades.append(AuditedTrade(
            trade_id=tid, signal_timestamp=position.get("signal_timestamp"),
            entry_timestamp=position["entry_timestamp"], exit_timestamp=df.index[-1],
            direction=position["direction"],
            signal_entry=position.get("signal_entry", position["entry_price"]),
            filled_entry=position["entry_price"], stop_loss=position["stop_loss"],
            take_profit=position["take_profit"], exit_price=t["exit_price"],
            exit_reason="end_of_data", equity_before=equity, stop_distance_price=sd,
            atr_value=position.get("atr_value", 0.0), configured_risk_pct=risk_pct,
            intended_dollar_risk=intended, raw_size=raw,
            rounded_size=position["size"], actual_stop_risk_dollars=a_risk,
            actual_risk_pct=a_pct, spread_cost=t["spread_cost"],
            slippage_cost=t["slippage_cost"], commission_cost=t["commission_cost"],
            gross_pnl=t["gross_pnl_usd"], net_pnl=t["net_pnl_usd"],
            equity_after=equity + t["net_pnl_usd"]))
        equity += t["net_pnl_usd"]
    dd = _drawdown_from_trades([t.net_pnl for t in trades], initial_equity)
    return {"trades": trades, "initial_equity": initial_equity, "final_equity": equity,
            "max_drawdown": dd, "total_trades": len(trades)}


class TrendCfg:
    htf_ema_period = 80; stf_fast_ema = 20; stf_slow_ema = 40
    atr_period = 14; atr_stop_mult = 2.0; r_multiple = 2.5
    signal_mode = "ema_cross"; warmup_bars = 50; time_exit_bars = 0
    same_candle_tp_sl_rule = "lost"


class BreakoutCfg:
    lookback = 40; atr_period = 14; atr_stop_mult = 2.0
    r_multiple = 2.5; breakout_atr_fraction = 0.3
    warmup_bars = 50; time_exit_bars = 0; same_candle_tp_sl_rule = "lost"


if __name__ == "__main__":
    df = load_us30()
    print(f"US30: {len(df)} bars, {df.index[0]} -> {df.index[-1]}")
    split = split_chronological(df, min_bars_per_segment=100)
    dev = split.development
    print(f"Dev: {len(dev)} bars")
    print(f"\n=== INSTRUMENT: US30 ===")
    print(f"  point_value: ${POINT_VALUE}/point")
    print(f"  spread: {SPREAD_POINTS} pts/side (${SPREAD_POINTS*POINT_VALUE}/side)")
    print(f"  slippage: {SLIPPAGE_POINTS} pts/side (${SLIPPAGE_POINTS*POINT_VALUE}/side)")
    print(f"  commission: {COMMISSION_PERCENT}%/side + ${COMMISION_PER_LOT}/lot")

    # Baseline 1: volatility-adjusted sizing
    r1 = run_audit(dev, generate_multi_speed_trend_signal, TrendCfg(), risk_pct=1.0)
    t1 = r1["trades"]
    print(f"\n=== MULTI-SPEED TREND (vol-adjusted, 1% risk) ===")
    print(f"Trades: {r1['total_trades']}, Final: ${r1['final_equity']:,.2f}, MaxDD: {r1['max_drawdown']:.2f}%")

    # Baseline 2: fixed-unit 1 contract
    r2 = run_audit(dev, generate_multi_speed_trend_signal, TrendCfg(), risk_pct=1.0, use_fixed_unit=True)
    t2 = r2["trades"]
    print(f"\n=== MULTI-SPEED TREND (fixed 1 contract) ===")
    print(f"Trades: {r2['total_trades']}, Final: ${r2['final_equity']:,.2f}, MaxDD: {r2['max_drawdown']:.2f}%")

    # Print 20 trade audit
    print(f"\n=== FIRST 20 TRADES (vol-adjusted) ===")
    hdr = f"{'ID':>3} {'Dir':>4} {'EqBefore':>10} {'Entry':>9} {'Stop':>9} {'SD':>6} {'ATR':>6} {'IntRsk':>7} {'Raw':>6} {'Size':>5} {'ActRsk':>7} {'ActRsk%':>7} {'Gross':>8} {'Net':>8} {'EqAfter':>10}"
    print(hdr)
    for t in t1[:20]:
        print(f"{t.trade_id:>3} {t.direction:>4} {t.equity_before:>10.2f} {t.filled_entry:>9.1f} "
              f"{t.stop_loss:>9.1f} {t.stop_distance_price:>6.1f} {t.atr_value:>6.1f} "
              f"{t.intended_dollar_risk:>7.2f} {t.raw_size:>6.2f} {t.rounded_size:>5.1f} "
              f"{t.actual_stop_risk_dollars:>7.2f} {t.actual_risk_pct:>7.3f} "
              f"{t.gross_pnl:>8.2f} {t.net_pnl:>8.2f} {t.equity_after:>10.2f}")

    # Risk verification
    errors = sum(1 for t in t1 if abs(t.actual_risk_pct - t.configured_risk_pct) > 0.15 and t.equity_before > 0)
    print(f"\nRisk mismatches (>0.15% diff): {errors}/{len(t1)}")

    # Cost decomp
    gross = sum(t.gross_pnl for t in t1)
    spd = sum(t.spread_cost for t in t1)
    slp = sum(t.slippage_cost for t in t1)
    com = sum(t.commission_cost for t in t1)
    net = sum(t.net_pnl for t in t1)
    print(f"\n=== COST DECOMPOSITION ===")
    print(f"  Gross: ${gross:,.2f}")
    print(f"  Spread: ${spd:,.2f}")
    print(f"  Slippage: ${slp:,.2f}")
    print(f"  Commission: ${com:,.2f}")
    print(f"  Net: ${net:,.2f}")
    if gross != 0:
        print(f"  Cost/Gross: {abs(spd+slp+com)/abs(gross)*100:.1f}%")

    # Trade distribution
    won = [t for t in t1 if t.net_pnl > 0]
    lost = [t for t in t1 if t.net_pnl <= 0]
    longs = [t for t in t1 if t.direction == "long"]
    shorts = [t for t in t1 if t.direction == "short"]
    print(f"\n=== DISTRIBUTION ===")
    print(f"  Long: {len(longs)}, Short: {len(shorts)}")
    print(f"  Won: {len(won)}, Lost: {len(lost)}")
    if won: print(f"  Avg win: ${np.mean([t.net_pnl for t in won]):,.2f}")
    if lost: print(f"  Avg loss: ${np.mean([t.net_pnl for t in lost]):,.2f}")
    reasons = {}
    for t in t1: reasons[t.exit_reason] = reasons.get(t.exit_reason, 0) + 1
    print(f"  Exit reasons: {reasons}")
    print(f"  Avg stop dist: {np.mean([t.stop_distance_price for t in t1]):.1f} pts")

    # Drawdown verification
    eq = r1["initial_equity"]
    peak = eq
    max_dd = 0.0
    for t in t1:
        eq += t.net_pnl
        peak = max(peak, eq)
        dd = (peak - eq) / peak * 100
        max_dd = max(max_dd, dd)
    print(f"\n=== DRAWDOWN VERIFICATION ===")
    print(f"  Recalculated max DD: {max_dd:.2f}%")
    print(f"  Stored max DD: {r1['max_drawdown']:.2f}%")
    print(f"  Final equity check: ${eq:,.2f} vs ${r1['final_equity']:,.2f}")

    # ATR breakout
    r3 = run_audit(dev, generate_atr_breakout_signal, BreakoutCfg(), risk_pct=1.0)
    print(f"\n=== ATR BREAKOUT (vol-adjusted, 1% risk) ===")
    print(f"Trades: {r3['total_trades']}, Final: ${r3['final_equity']:,.2f}, MaxDD: {r3['max_drawdown']:.2f}%")

    # Summary
    print(f"\n=== AUDIT SUMMARY ===")
    print(f"  multi_speed_trend vol-adj: MaxDD={r1['max_drawdown']:.2f}%")
    print(f"  multi_speed_trend fixed:   MaxDD={r2['max_drawdown']:.2f}%")
    print(f"  atr_breakout vol-adj:      MaxDD={r3['max_drawdown']:.2f}%")
    if r1['max_drawdown'] > 50:
        print(f"  VERDICT: FAIL_RISK — drawdown exceeds 50% limit")

"""
Drawdown and sizing audit for FLOW research pipeline.
DO NOT optimise strategies. Only audit and report.
"""
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.services.cost_model import CostModel, get_cost_model
from app.services.position_sizing import PositionSizer
from app.services.data_splitter import split_chronological
from app.services.research_strategies import (
    generate_multi_speed_trend_signal,
    generate_atr_breakout_signal,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
US30_CSV = PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv"


def load_us30():
    df = pd.read_csv(US30_CSV, index_col=0, parse_dates=True)
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna()


# Explicit instrument specification
POINT_VALUE = 5.0       # $ per index point for US30
MIN_LOT = 0.1
MAX_LOT = 100.0
LOT_STEP = 0.1
SPREAD_POINTS = 2.0     # half-spread per side
SLIPPAGE_POINTS = 1.0   # per side
COMMISION_PER_LOT = 0.0
COMMISSION_PERCENT = 0.02  # per side
OVERNIGHT_BPS = 5.0


@dataclass
class AuditedTrade:
    trade_id: int
    signal_timestamp: Any
    entry_timestamp: Any
    exit_timestamp: Any
    direction: str
    signal_entry: float
    filled_entry: float
    stop_loss: float
    take_profit: float
    exit_price: float
    exit_reason: str
    equity_before: float
    stop_distance_price: float
    atr_value: float
    configured_risk_pct: float
    intended_dollar_risk: float
    raw_size: float
    rounded_size: float
    actual_stop_risk_dollars: float
    actual_risk_pct: float
    spread_cost: float
    slippage_cost: float
    commission_cost: float
    gross_pnl: float
    net_pnl: float
    equity_after: float
