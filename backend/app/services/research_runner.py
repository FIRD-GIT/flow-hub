"""Research backtest runner for FLOW Hub."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from app.services.cost_model import CostModel, get_cost_model
from app.services.position_sizing import PositionSizer
from app.services.monte_carlo import run_trade_order_mc, run_bootstrap_mc, monte_carlo_to_dict


@dataclass
class BacktestResult:
    segment: str
    trades: List[Dict[str, Any]]
    initial_equity: float
    final_equity: float
    gross_pnl: float
    net_pnl: float
    total_fees: float
    spread_cost: float
    slippage_cost: float
    commission_cost: float
    financing_cost: float
    n_trades: int
    n_won: int
    n_lost: int
    win_rate: float
    profit_factor: Optional[float]
    expectancy: float
    max_drawdown_pct: float
    avg_holding_bars: float = 0.0
    long_trades: int = 0
    short_trades: int = 0
    rejected_by_cost: int = 0
    rejected_by_gap_stop: int = 0
    rejected_by_gap_target: int = 0
    insufficient_data: bool = False


@dataclass
class ResearchReport:
    strategy_id: str
    strategy_name: str
    version: str
    family: str
    instrument: str
    timeframe: str
    thesis: str
    parameters: Dict[str, Any]
    cost_scenario: str = "base"
    data_quality: Dict[str, Any] = field(default_factory=dict)
    splits: Dict[str, BacktestResult] = field(default_factory=dict)
    monte_carlo: Optional[Dict[str, Any]] = None
    cost_stress: Dict[str, Any] = field(default_factory=dict)
    status: str = "draft"
    approval_status: str = "INSUFFICIENT_DATA"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    failures: List[str] = field(default_factory=list)
    thesis_summary: str = ""


def _check_entry_fill(signal, bar):
    """Check if entry fills on the next bar."""
    entry = signal["entry"]
    direction = signal["signal_type"]
    if direction == "long":
        if bar["low"] <= entry:
            return float(bar["open"])
    else:
        if bar["high"] >= entry:
            return float(bar["open"])
    return None


def _check_exit(position, bar, bar_index, config):
    """Check if position exits on this bar."""
    direction = position["direction"]
    sl = position["stop_loss"]
    tp = position["take_profit"]
    time_exit = int(getattr(config, "time_exit_bars", 0))
    if time_exit > 0 and (bar_index - position['entry_bar_index']) >= time_exit:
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
    """Close a position and compute P&L.

    COST CONVENTION (each cost applied EXACTLY ONCE per round trip):
      - Spread     : charged for both sides as an explicit monetary cost
                     (half-spread per side, so one full spread per round trip).
      - Slippage   : charged for both sides as an explicit monetary cost.
      - Commission : charged per side.
      - Financing  : charged per night held (caller supplies it where relevant).

    The RAW exit price is used to compute gross P&L. We deliberately do NOT
    additionally shift the exit price adversely via `adverse_exit_fill`, because
    the explicit spread/slippage charges above already cover both sides of the
    round trip. Shifting the exit price *and* charging both sides charged THREE
    sides of spread/slippage instead of two -- a 50% overcharge on every trade.
    This was the "fees are unrealistically high" defect; see
    reports/audit_artifacts/COST_ACCOUNTING_BUG.md.

    `gross_pnl_usd` is therefore genuine gross (pre-cost) P&L, and
    `net_pnl_usd = gross_pnl_usd - total_cost`, so the cost decomposition in
    every report reconciles exactly.
    """
    direction = position["direction"]
    entry_price = position["entry_price"]
    size = position["size"]
    if direction == "long":
        gross_pnl_points = exit_price - entry_price
    else:
        gross_pnl_points = entry_price - exit_price
    sc = cost_model.spread_points_per_side() * size * cost_model.profile.point_value * 2
    slc = cost_model.slippage_points_per_side() * size * cost_model.profile.point_value * 2
    com = cost_model.commission_round_trip(entry_price, size)
    total_cost = sc + slc + com
    gross_pnl = gross_pnl_points * size * cost_model.profile.point_value
    net_pnl = gross_pnl - total_cost
    return {
        "direction": direction,
        "entry_price": entry_price,
        "exit_price": exit_price,
        "signal_timestamp": position.get("signal_timestamp"),
        "entry_timestamp": position["entry_timestamp"],
        "exit_timestamp": exit_timestamp,
        "size": size,
        "exit_reason": reason,
        "stop_loss": position.get("stop_loss"),
        "take_profit": position.get("take_profit"),
        "stop_distance": position.get("stop_distance"),
        "atr_value": position.get("atr_value"),
        "point_value": position.get("point_value"),
        "equity_at_entry": position.get("equity_at_entry"),
        "intended_risk_usd": position.get("intended_risk_usd"),
        "actual_risk_usd": position.get("actual_risk_usd"),
        "risk_pct_of_equity": position.get("risk_pct_of_equity"),
        "commission_cost": round(com, 6),
        "r_multiple": (net_pnl / position["actual_risk_usd"])
        if position.get("actual_risk_usd") else None,
        "gross_pnl_usd": round(gross_pnl, 6),
        "net_pnl_usd": round(net_pnl, 6),
        "spread_cost": round(sc, 6),
        "slippage_cost": round(slc, 6),
        "total_cost": round(total_cost, 6),
        "outcome": "won" if net_pnl > 0 else "lost",
    }


def _compute_backtest_result(trades, initial_equity, final_equity, max_dd_pct,
                             rejected_cost, segment_name,
                             rejected_gap_stop=0, rejected_gap_target=0):
    """Compute summary metrics from trade list."""
    if not trades:
        return BacktestResult(
            segment=segment_name, trades=[], initial_equity=initial_equity,
            final_equity=initial_equity, gross_pnl=0.0, net_pnl=0.0,
            total_fees=0.0, spread_cost=0.0, slippage_cost=0.0,
            commission_cost=0.0, financing_cost=0.0,
            n_trades=0, n_won=0, n_lost=0,
            win_rate=0.0, profit_factor=None, expectancy=0.0,
            max_drawdown_pct=0.0, avg_holding_bars=0.0,
            long_trades=0, short_trades=0, rejected_by_cost=rejected_cost,
            rejected_by_gap_stop=rejected_gap_stop,
            rejected_by_gap_target=rejected_gap_target,
        )
    net_pnl = sum(t["net_pnl_usd"] for t in trades)
    total_spread = sum(t.get("spread_cost", 0) for t in trades)
    total_slip = sum(t.get("slippage_cost", 0) for t in trades)
    total_commission = sum(t.get("commission_cost", 0) for t in trades)
    won_trades = [t for t in trades if t["net_pnl_usd"] > 0]
    lost_trades = [t for t in trades if t["net_pnl_usd"] <= 0]
    n_resolved = len(won_trades) + len(lost_trades)
    gross_profit = sum(t["net_pnl_usd"] for t in won_trades)
    gross_loss = abs(sum(t["net_pnl_usd"] for t in lost_trades))
    long_trades = [t for t in trades if t["direction"] == "long"]
    short_trades = [t for t in trades if t["direction"] == "short"]
    holding_bars = []
    for t in trades:
        sig_ts = t.get("signal_timestamp")
        exit_ts = t.get("exit_timestamp")
        if sig_ts is not None and exit_ts is not None:
            try:
                holding_bars.append((exit_ts - sig_ts).total_seconds() / 3600.0)
            except (TypeError, AttributeError):
                pass
    avg_hold = sum(holding_bars) / len(holding_bars) if holding_bars else 0.0
    return BacktestResult(
        segment=segment_name, trades=trades,
        initial_equity=initial_equity, final_equity=final_equity,
        gross_pnl=sum(t["gross_pnl_usd"] for t in trades),
        net_pnl=net_pnl, total_fees=total_spread + total_slip + total_commission,
        spread_cost=total_spread, slippage_cost=total_slip,
        commission_cost=total_commission,
        financing_cost=0.0, n_trades=len(trades),
        n_won=len(won_trades), n_lost=len(lost_trades),
        win_rate=len(won_trades) / n_resolved * 100.0 if n_resolved > 0 else 0.0,
        profit_factor=round(gross_profit / gross_loss, 4) if gross_loss > 0 else None,
        expectancy=net_pnl / len(trades) if trades else 0.0,
        max_drawdown_pct=max_dd_pct, avg_holding_bars=avg_hold,
        long_trades=len(long_trades), short_trades=len(short_trades),
        rejected_by_cost=rejected_cost,
        rejected_by_gap_stop=rejected_gap_stop,
        rejected_by_gap_target=rejected_gap_target,
    )


def run_strategy_backtest(
    df, generator_fn, config, symbol,
    initial_equity=10000.0, cost_model=None, sizer=None,
    cost_efficiency_threshold=0.5, segment_name="development",
):
    """Run a single strategy backtest on a DataFrame segment."""
    if cost_model is None:
        cost_model = get_cost_model(symbol)
    if sizer is None:
        sizer = PositionSizer(point_value=cost_model.profile.point_value)

    trades = []
    rejected_cost = 0
    rejected_gap_stop = 0
    rejected_gap_target = 0
    equity = initial_equity
    peak_equity = equity
    max_dd_pct = 0.0

    warmup = int(getattr(config, "warmup_bars", 50))
    if len(df) < warmup + 2:
        return BacktestResult(
            segment=segment_name, trades=[], initial_equity=initial_equity,
            final_equity=initial_equity, gross_pnl=0.0, net_pnl=0.0,
            total_fees=0.0, spread_cost=0.0, slippage_cost=0.0,
            financing_cost=0.0, n_trades=0, n_won=0, n_lost=0,
            win_rate=0.0, profit_factor=None, expectancy=0.0,
            max_drawdown_pct=0.0, avg_holding_bars=0.0,
            long_trades=0, short_trades=0, rejected_by_cost=0,
            insufficient_data=True,
        )

    position = None

    for i in range(warmup, len(df)):
        current_bar = df.iloc[i]
        timestamp = df.index[i]
        history = df.iloc[:i]

        if position is not None:
            exit_price, exit_reason = _check_exit(position, current_bar, i, config)
            if exit_reason is not None:
                trade = _close_position(position, exit_price, exit_reason, cost_model, timestamp)
                trades.append(trade)
                equity += trade["net_pnl_usd"]
                peak_equity = max(peak_equity, equity)
                dd = (peak_equity - equity) / peak_equity * 100.0 if peak_equity > 0 else 0.0
                max_dd_pct = max(max_dd_pct, dd)
                position = None

        if position is None:
            signal = generator_fn(symbol, history, timestamp, config)
            if signal is not None:
                entry_price = signal["entry"]
                stop_loss = signal["stop_loss"]
                direction = signal["signal_type"]
                stop_dist = abs(entry_price - stop_loss)

                if not cost_model.is_cost_efficient(stop_dist, threshold=cost_efficiency_threshold):
                    rejected_cost += 1
                    continue

                size_result = sizer.size_trade(equity, stop_dist)
                if size_result.rejected:
                    continue

                if i + 1 < len(df):
                    next_bar = df.iloc[i + 1]
                    filled = _check_entry_fill(signal, next_bar)
                    if filled is not None:
                        # Gap-through validation: the fill must sit on the
                        # profitable side of the stop (and not beyond the
                        # target). A fill beyond the stop invalidates the
                        # risk model; a fill beyond the target is a free
                        # win that is conservatively skipped.
                        stop_loss_v = float(stop_loss)
                        take_profit_v = signal.get("take_profit")
                        if direction == "long":
                            if filled <= stop_loss_v:
                                rejected_gap_stop += 1
                                continue
                            if take_profit_v is not None and filled >= float(take_profit_v):
                                rejected_gap_target += 1
                                continue
                        else:
                            if filled >= stop_loss_v:
                                rejected_gap_stop += 1
                                continue
                            if take_profit_v is not None and filled <= float(take_profit_v):
                                rejected_gap_target += 1
                                continue
                        # Sizing must use distance from the ACTUAL fill to
                        # the stop, not the signal-bar close.
                        fill_stop_dist = abs(filled - stop_loss_v)
                        if fill_stop_dist <= 0:
                            rejected_gap_stop += 1
                            continue
                        if not cost_model.is_cost_efficient(
                                fill_stop_dist, threshold=cost_efficiency_threshold):
                            rejected_cost += 1
                            continue
                        size_result = sizer.size_trade(equity, fill_stop_dist)
                        if size_result.rejected:
                            continue
                        intended_risk = equity * sizer.risk_per_trade_percent / 100.0
                        actual_risk = (size_result.size * fill_stop_dist
                                       * cost_model.profile.point_value)
                        position = {
                            "direction": direction,
                            "entry_price": filled,
                            "stop_loss": stop_loss_v,
                            "take_profit": signal["take_profit"],
                            "entry_bar_index": i + 1,
                            "size": size_result.size,
                            "signal_timestamp": timestamp,
                            "entry_timestamp": df.index[i + 1],
                            "stop_distance": fill_stop_dist,
                            "atr_value": signal.get("atr_value", 0.0),
                            "equity_at_entry": equity,
                            "point_value": cost_model.profile.point_value,
                            "intended_risk_usd": intended_risk,
                            "actual_risk_usd": actual_risk,
                            "risk_pct_of_equity": (actual_risk / equity * 100.0) if equity > 0 else 0.0,
                        }

    if position is not None:
        last_bar = df.iloc[-1]
        # Pass the RAW close; _close_position applies explicit spread/slippage/commission costs exactly once per round trip.
        exit_price = float(last_bar["close"])
        trade = _close_position(position, exit_price, "end_of_data", cost_model, df.index[-1])
        trades.append(trade)
        equity += trade["net_pnl_usd"]
        peak_equity = max(peak_equity, equity)
        dd = (peak_equity - equity) / peak_equity * 100.0 if peak_equity > 0 else 0.0
        max_dd_pct = max(max_dd_pct, dd)

    return _compute_backtest_result(trades, initial_equity, equity, max_dd_pct,
                                     rejected_cost, segment_name,
                                     rejected_gap_stop, rejected_gap_target)
