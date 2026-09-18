"""
Audit utilities for FLOW research pipeline.

Provides:
- Corrected trade-level audit logging (entry-time equity, not close-time)
- Independent metric verification
- Regression test support
- Research registry integration
- Rejected-strategy catalogue
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from app.services.cost_model import CostModel, get_cost_model
from app.services.position_sizing import PositionSizer


@dataclass(frozen=True)
class InstrumentSpec:
    symbol: str
    point_value: float
    min_lot: float = 0.1
    max_lot: float = 100.0
    lot_step: float = 0.1
    spread_points: float = 2.0
    slippage_points: float = 1.0
    commission_per_lot: float = 0.0
    commission_percent: float = 0.02
    overnight_bps: float = 5.0

    @staticmethod
    def us30():
        return InstrumentSpec(symbol="US30", point_value=5.0, spread_points=1.0, slippage_points=0.3, commission_percent=0.0, overnight_bps=2.5)

    def describe(self):
        return {"symbol": self.symbol, "point_value": self.point_value,
                "min_lot": self.min_lot, "max_lot": self.max_lot, "lot_step": self.lot_step,
                "spread_pts": self.spread_points, "slippage_pts": self.slippage_points,
                "commission_pct": self.commission_percent, "overnight_bps": self.overnight_bps}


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
    equity_at_entry: float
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
    financing_cost: float
    gross_pnl: float
    net_pnl: float
    equity_after_exit: float


def calculate_drawdown(pnls, initial_equity):
    equity = initial_equity
    peak = equity
    max_dd = 0.0
    curve = [equity]
    for pnl in pnls:
        equity += pnl
        curve.append(equity)
        peak = max(peak, equity)
        dd = (peak - equity) / peak * 100.0 if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
    return round(max_dd, 4), curve



def verify_equity_curve(trades, initial_equity):
    equity = initial_equity
    peak = equity
    max_dd = 0.0
    errors = []
    for t in trades:
        if abs(t.equity_at_entry - equity) > 0.01:
            errors.append(f"Trade {t.trade_id}: equity_at_entry={t.equity_at_entry:.2f} != running={equity:.2f}")
        equity += t.net_pnl
        peak = max(peak, equity)
        dd = (peak - equity) / peak * 100.0 if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
        if abs(t.equity_after_exit - equity) > 0.01:
            errors.append(f"Trade {t.trade_id}: equity_after_exit mismatch")
    return {"final_equity": equity, "peak_equity": peak, "max_drawdown": round(max_dd, 4),
            "errors": errors, "verified": len(errors) == 0}


def cost_decomposition(trades):
    gross = sum(t.gross_pnl for t in trades)
    spread = sum(t.spread_cost for t in trades)
    slippage = sum(t.slippage_cost for t in trades)
    commission = sum(t.commission_cost for t in trades)
    financing = sum(t.financing_cost for t in trades)
    total = spread + slippage + commission + financing
    net = sum(t.net_pnl for t in trades)
    return {"gross_pnl": round(gross, 2), "spread_cost": round(spread, 2),
            "slippage_cost": round(slippage, 2), "commission_cost": round(commission, 2),
            "financing_cost": round(financing, 2), "total_cost": round(total, 2),
            "net_pnl": round(net, 2),
            "cost_pct_gross": round(total / abs(gross) * 100, 2) if gross != 0 else None}


def verify_risk_allocation(trades, tolerance=0.05, lot_step=None):
    """Verify actual stop risk matches configured risk per trade.

    tolerance: relative tolerance (e.g. 0.05 = 5%).
    lot_step: when provided, deviations caused by rounding the position size
    to the lot step are accepted up to one full step of the raw size. This
    prevents false mismatches when intended risk is small relative to the
    minimum tradable increment.
    """
    mismatches = []
    for t in trades:
        if t.equity_at_entry > 0:
            expected = t.equity_at_entry * t.configured_risk_pct / 100.0
            if expected > 0:
                ratio = t.actual_stop_risk_dollars / expected
                allowed = tolerance
                if lot_step is not None and t.raw_size > 0:
                    allowed = max(allowed, lot_step / t.raw_size)
                if abs(ratio - 1.0) > allowed:
                    mismatches.append({"trade_id": t.trade_id, "expected": round(expected, 4),
                                       "actual": round(t.actual_stop_risk_dollars, 4), "ratio": round(ratio, 4)})
    return {"total": len(trades), "mismatches": len(mismatches), "verified": len(mismatches) == 0}


@dataclass
class RejectedStrategy:
    strategy_id: str
    strategy_name: str
    family: str
    instrument: str
    timeframe: str
    status: str = "rejected"
    failure_code: str = "FAIL_RISK"
    failure_reasons: List[str] = field(default_factory=list)
    audit_summary: Dict[str, Any] = field(default_factory=dict)
    rejected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    notes: str = ""


_rejected_catalogue: List[RejectedStrategy] = []


def record_rejection(entry):
    _rejected_catalogue.append(entry)


def get_rejected_catalogue():
    return list(_rejected_catalogue)


def rejected_to_dict_list():
    """Convert the rejected-strategy catalogue to a list of plain dicts."""
    return [
        {
            "strategy_id": e.strategy_id,
            "strategy_name": e.strategy_name,
            "family": e.family,
            "instrument": e.instrument,
            "timeframe": e.timeframe,
            "status": e.status,
            "failure_code": e.failure_code,
            "failure_reasons": list(e.failure_reasons),
            "audit_summary": dict(e.audit_summary),
            "rejected_at": e.rejected_at,
            "notes": e.notes,
        }
        for e in _rejected_catalogue
    ]


def _audit_trade_dicts2(trades, risk_pct):
    """Convert runner trade dicts to AuditedTrade and verify independently."""
    audited, errors, equity = [], [], INITIAL_EQUITY
    for i, t in enumerate(trades):
        sd, pv = t["stop_distance"], t["point_value"]
        intended = t["intended_risk_usd"]
        raw = intended / (sd * pv) if sd and pv and sd > 0 else 0.0
        equity += t["net_pnl_usd"]
        audited.append(AuditedTrade(
            trade_id=i,
            signal_timestamp=t["signal_timestamp"],
            entry_timestamp=t["entry_timestamp"],
            exit_timestamp=t["exit_timestamp"],
            direction=t["direction"],
            signal_entry=t["signal_entry"],
            filled_entry=t["entry_price"],
            stop_loss=t["stop_loss"],
            take_profit=t.get("take_profit"),
            exit_price=t["exit_price"],
            exit_reason=t["exit_reason"],
            equity_at_entry=t["equity_at_entry"],
            stop_distance_price=sd,
            atr_value=t["atr_value"],
            configured_risk_pct=risk_pct,
            intended_dollar_risk=intended,
            raw_size=raw,
            rounded_size=t["size"],
            actual_stop_risk_dollars=t["actual_risk_usd"],
            actual_risk_pct=t["risk_pct_of_equity"],
            spread_cost=t["spread_cost"],
            slippage_cost=t["slippage_cost"],
            commission_cost=t["commission_cost"],
            financing_cost=0.0,
            gross_pnl=t["gross_pnl_usd"],
            net_pnl=t["net_pnl_usd"],
            equity_after_exit=equity,
        ))
        # No double-counting: gross == net + all costs, exactly once per trade.
        recomputed = (t["gross_pnl_usd"] - t["spread_cost"] - t["slippage_cost"]
                      - t["commission_cost"])
        if abs(recomputed - t["net_pnl_usd"]) > 0.01:
            errors.append(f"trade {i}: gross-net-cost mismatch "
                          f"({recomputed:.4f} vs {t['net_pnl_usd']:.4f})")
    return audited, errors


def full_audit2(trades, runner_max_dd, risk_pct=1.0):
    """Independent audit of a trade list. Returns (report, audited_trades)."""
    spec = InstrumentSpec.us30()
    audited, errors = _audit_trade_dicts2(trades, risk_pct)
    eq = verify_equity_curve(audited, INITIAL_EQUITY)
    risk = verify_risk_allocation(audited, tolerance=0.05, lot_step=0.01)
    costs = cost_decomposition(audited)
    ind_dd, _ = calculate_drawdown([t.net_pnl for t in audited], INITIAL_EQUITY)
    # Overlap: single-position engine must produce non-overlapping intervals.
    overlaps, prev_exit = 0, None
    for t in audited:
        if prev_exit is not None and t.entry_timestamp <= prev_exit:
            overlaps += 1
        if t.exit_timestamp is not None:
            prev_exit = t.exit_timestamp
    # Lookahead: entry must be strictly after signal (entry fills next bar).
    lookahead = sum(1 for t in audited if t.entry_timestamp <= t.signal_timestamp)
    dd_match = abs(ind_dd - runner_max_dd) <= 0.05
    passed = (eq["verified"] and risk["verified"] and not errors
              and overlaps == 0 and lookahead == 0 and dd_match)
    return {
        "instrument_spec": spec.describe(),
        "n_trades": len(audited),
        "equity_verification": eq,
        "risk_allocation": risk,
        "cost_decomposition": costs,
        "independent_max_drawdown_pct": ind_dd,
        "runner_max_drawdown_pct": round(runner_max_dd, 4),
        "drawdown_match": dd_match,
        "overlapping_positions": overlaps,
        "lookahead_violations": lookahead,
        "accounting_errors": errors,
        "passed": passed,
    }, audited


def run_walk_forward_windows2(
    df,
    trades,
    cfg,
    n_windows=2,
    dev_split=0.7,
    val_split=0.15,
    holdout_split=0.15,
    seed=123,
):
    """Refactored walk-forward for SSRN candidates.
    Operates on a sequence of trade dicts and their timestamps.
    """
    from app.services.data_splitter import split_chronological
    import numpy as np
    rng = np.random.default_rng(seed)

    windows = []
    total_bars = len(df)
    window_len = int((total_bars - 2000) / n_windows)

    for w in range(n_windows):
        start = 2000 + w * window_len
        end = start + window_len
        if end > total_bars:
            break
        window_df = df.iloc[start:end]

        window_trades = [
            t for t in trades
            if window_df.index[0] <= t["entry_timestamp"] <= window_df.index[-1]
        ]

        wnet = sum(t["net_pnl_usd"] for t in window_trades)
        wdd, _ = calculate_drawdown([t["net_pnl_usd"] for t in window_trades], INITIAL_EQUITY)

        windows.append({
            "window": w + 1,
            "start_bar": start,
            "end_bar": end,
            "bars": len(window_df),
            "trades": len(window_trades),
            "net_pnl": round(wnet, 2),
            "profit_factor": round(
                sum(max(0, t["net_pnl_usd"]) for t in window_trades) /
                max(1e-6, sum(abs(t["net_pnl_usd"]) for t in window_trades if t["net_pnl_usd"] < 0)),
                4
            ),
            "max_drawdown_pct": round(wdd, 4),
        })

    return windows


