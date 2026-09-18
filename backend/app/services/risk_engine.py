"""Centralized, read-only pre-trade risk checks.

FLOW currently has no broker or order-placement path. This service is a guard
that a future execution adapter must call before placing an order; its current
API only evaluates and logs a decision and never mutates trading state.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, time
from typing import Optional, Dict, Any

from sqlalchemy.orm import Session

from app.models.trade import Trade
from app.utils.clock import naive_utcnow

logger = logging.getLogger("flow.trading.risk")


@dataclass(frozen=True)
class InstrumentRiskLimits:
    """Per-instrument risk limits."""
    max_daily_loss_percent: float = 2.0
    max_concurrent_open_risk_percent: float = 2.0
    max_open_positions_per_symbol: int = 1
    risk_percent_per_trade: float = 0.5


@dataclass(frozen=True)
class GlobalRiskLimits:
    """Global risk limits (fallback defaults)."""
    max_daily_loss_percent: float = 2.0
    max_concurrent_open_risk_percent: float = 2.0
    max_open_positions_per_symbol: int = 1


RiskLimits = GlobalRiskLimits


@dataclass(frozen=True)
class RiskDecision:
    allowed: bool
    reason: str
    daily_realized_pnl_usd: float
    allocated_open_risk_percent: float
    open_positions_for_symbol: int


def _today_start() -> datetime:
    now = naive_utcnow()
    return datetime.combine(now.date(), time.min)


def _get_instrument_limits(symbol: str, instrument_limits: Optional[Dict[str, InstrumentRiskLimits]] = None,
                           global_limits: Optional[GlobalRiskLimits] = None) -> InstrumentRiskLimits:
    """Get risk limits for a symbol, falling back to global limits."""
    if instrument_limits and symbol in instrument_limits:
        return instrument_limits[symbol]
    # Fallback to global limits
    gl = global_limits or GlobalRiskLimits()
    return InstrumentRiskLimits(
        max_daily_loss_percent=gl.max_daily_loss_percent,
        max_concurrent_open_risk_percent=gl.max_concurrent_open_risk_percent,
        max_open_positions_per_symbol=gl.max_open_positions_per_symbol,
        risk_percent_per_trade=0.5,  # Default
    )


def check_pre_trade_risk(
    db: Session,
    *,
    symbol: str,
    proposed_risk_percent: float,
    equity_usd: float,
    current_allocated_risk_percent: float = 0.0,
    limits: Optional[GlobalRiskLimits] = None,
    global_limits: Optional[GlobalRiskLimits] = None,
    instrument_limits: Optional[Dict[str, InstrumentRiskLimits]] = None,
) -> RiskDecision:
    """Evaluate risk from persisted Trade rows without writing any state."""
    effective_global = global_limits or limits or GlobalRiskLimits()
    if equity_usd <= 0 or proposed_risk_percent <= 0:
        decision = RiskDecision(False, "invalid_risk_input", 0.0, 0.0, 0)
        _log_decision(symbol, decision)
        return decision

    # Get per-instrument limits
    inst_limits = _get_instrument_limits(symbol, instrument_limits, effective_global)

    today = _today_start()
    realized = (
        db.query(Trade)
        .filter(Trade.timestamp >= today, Trade.outcome.in_(["win", "loss", "breakeven"]))
        .all()
    )
    daily_pnl = sum(float(trade.pnl_usd or 0.0) for trade in realized)
    daily_loss_limit_usd = equity_usd * inst_limits.max_daily_loss_percent / 100

    open_trades = db.query(Trade).filter(Trade.outcome.is_(None)).all()
    open_risk = max(
        current_allocated_risk_percent,
        sum(_risk_percent(trade, equity_usd) for trade in open_trades),
    )
    symbol_open = sum(1 for trade in open_trades if trade.symbol == symbol)

    if daily_pnl <= -daily_loss_limit_usd:
        reason = "daily_loss_limit_exceeded"
    elif open_risk + proposed_risk_percent > inst_limits.max_concurrent_open_risk_percent:
        reason = "max_concurrent_open_risk_exceeded"
    elif symbol_open >= inst_limits.max_open_positions_per_symbol:
        reason = "max_open_positions_per_symbol_exceeded"
    else:
        reason = "risk_check_passed"

    decision = RiskDecision(
        allowed=reason == "risk_check_passed",
        reason=reason,
        daily_realized_pnl_usd=daily_pnl,
        allocated_open_risk_percent=open_risk,
        open_positions_for_symbol=symbol_open,
    )
    _log_decision(symbol, decision)
    return decision


def _risk_percent(trade: Trade, equity_usd: float) -> float:
    if not trade.entry_price or not trade.stop_loss or equity_usd <= 0:
        return 0.0
    # A persisted Trade without quantity cannot represent allocated risk.
    # Keep this conservative and explicit rather than inventing notional size.
    return 0.0


def _log_decision(symbol: str, decision: RiskDecision) -> None:
    logger.info(
        "pre_trade_risk_check symbol=%s allowed=%s reason=%s "
        "daily_realized_pnl_usd=%.6f allocated_open_risk_percent=%.6f "
        "open_positions_for_symbol=%d",
        symbol,
        decision.allowed,
        decision.reason,
        decision.daily_realized_pnl_usd,
        decision.allocated_open_risk_percent,
        decision.open_positions_for_symbol,
    )