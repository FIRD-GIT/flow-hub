"""
Portfolio Router
Aggregated trading performance summary - DB only, never calls the LLM.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.config import settings
from app.database import get_db
from app.models.trade import Trade
from app.models.signal import Signal

router = APIRouter()


@router.get("/summary")
async def portfolio_summary(db: Session = Depends(get_db)):
    """Portfolio performance summary for dashboard rendering - DB only."""
    # Trade aggregates
    total_trades = db.query(func.count(Trade.id)).scalar() or 0
    wins = db.query(func.count(Trade.id)).filter(Trade.outcome == "win").scalar() or 0
    losses = db.query(func.count(Trade.id)).filter(Trade.outcome == "loss").scalar() or 0
    breakeven = (
        db.query(func.count(Trade.id)).filter(Trade.outcome == "breakeven").scalar() or 0
    )
    total_pnl_usd = db.query(func.coalesce(func.sum(Trade.pnl_usd), 0.0)).scalar() or 0.0
    avg_pnl_percent = (
        db.query(func.coalesce(func.avg(Trade.pnl_percent), 0.0)).scalar() or 0.0
    )

    closed = wins + losses + breakeven
    win_rate = (wins / closed * 100.0) if closed > 0 else 0.0

    # Signal counts
    total_signals = db.query(func.count(Signal.id)).scalar() or 0
    pending_signals = (
        db.query(func.count(Signal.id)).filter(Signal.outcome == "pending").scalar() or 0
    )

    return {
        "total_trades": total_trades,
        "closed_trades": closed,
        "wins": wins,
        "losses": losses,
        "breakeven": breakeven,
        "win_rate_percent": round(win_rate, 2),
        "total_pnl_usd": round(total_pnl_usd, 2),
        "avg_pnl_percent": round(avg_pnl_percent, 2),
        "total_signals": total_signals,
        "pending_signals": pending_signals,
        # Risk guardrails (alerts/paper-trading only - never auto-executed),
        # sourced from configuration instead of hard-coded literals.
        "risk_per_trade_percent": settings.RISK_PER_TRADE_PERCENT,
        "max_total_risk_percent": settings.MAX_TOTAL_RISK_PERCENT,
    }
