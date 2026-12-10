import logging
import json
import glob
import secrets
from pathlib import Path
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database import get_db
from app.models.signal import Signal
from app.models.trade import Trade
from app.models.activity_log import ActivityLog
from app.models.paper_risk_config import PaperRiskConfig
from app.models.paper_trade import PaperTrade
from app.models.macro import MacroBrief, MacroCalendarEvent, MacroObservation, MacroSourceStatus
from app.schemas.signal import SignalCreate, SignalResponse
from app.schemas.trade import TradeCreate, TradeUpdate, TradeResponse
from app.services.trading_bot import get_price, generate_signal, get_ohlc
from app.schemas.backtest import BacktestRequest
from app.services.backtest_engine import BacktestConfig, run_backtest as run_backtest_engine
from app.services.risk_engine import RiskLimits, check_pre_trade_risk
from app.services.macro_analysis import SUPPORTED_SYMBOLS, generate_macro_briefs
from app.services.macro_sources import update_macro_sources
from app.services.paper_trade_manager import (
    close_paper_trade_manually,
    update_open_paper_trades,
)
from app.config import settings
from pydantic import BaseModel, Field


logger = logging.getLogger("flow.trading")

router = APIRouter()


class RiskCheckRequest(BaseModel):
    symbol: str
    proposed_risk_percent: float = Field(gt=0)
    equity_usd: float = Field(gt=0)
    current_allocated_risk_percent: float = Field(default=0.0, ge=0)


class PaperTradeManualClose(BaseModel):
    exit_price: float = Field(gt=0, allow_inf_nan=False)


def require_paper_control_token(
    x_paper_risk_token: str | None = Header(default=None),
) -> None:
    expected = settings.PAPER_RISK_CONFIG_TOKEN
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="PAPER_RISK_CONFIG_TOKEN is not configured",
        )
    if x_paper_risk_token is None or not secrets.compare_digest(
        expected, x_paper_risk_token
    ):
        raise HTTPException(status_code=401, detail="Invalid control credentials")


def _paper_trade_payload(trade: PaperTrade) -> dict:
    return {
        "id": trade.id,
        "strategy_name": trade.strategy_name,
        "symbol": trade.symbol,
        "side": trade.side,
        "requested_entry": trade.requested_entry,
        "actual_fill": trade.actual_fill,
        "requested_stop": trade.requested_stop,
        "requested_target": trade.requested_target,
        "size": trade.size,
        "risk_pct": trade.risk_pct,
        "risk_amount": trade.risk_amount,
        "macro_bias": trade.macro_bias,
        "timeframe": trade.timeframe,
        "source_setup": trade.source_setup,
        "status": trade.status,
        "exit_price": trade.exit_price,
        "exit_timestamp": trade.exit_timestamp,
        "exit_reason": trade.exit_reason,
        "gross_pnl": trade.gross_pnl,
        "net_pnl": trade.net_pnl,
        "created_at": trade.created_at,
    }


@router.get("/macro-context")
async def macro_context(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Return persisted macro evidence and non-actionable research briefs."""
    statuses = db.query(MacroSourceStatus).order_by(MacroSourceStatus.source.asc()).all()
    observations = (
        db.query(MacroObservation)
        .order_by(MacroObservation.observed_at.desc())
        .limit(limit)
        .all()
    )
    events = (
        db.query(MacroCalendarEvent)
        .order_by(MacroCalendarEvent.scheduled_at.desc())
        .limit(limit)
        .all()
    )
    recent_briefs = (
        db.query(MacroBrief)
        .order_by(MacroBrief.generated_at.desc())
        .limit(limit)
        .all()
    )
    latest_by_symbol = {}
    for brief in recent_briefs:
        latest_by_symbol.setdefault(brief.symbol, brief)

    return {
        "source_status": [
            {
                "source": item.source,
                "status": item.status,
                "checked_at": item.checked_at,
                "succeeded_at": item.succeeded_at,
                "records_count": item.records_count,
                "error_code": item.error_code,
            }
            for item in statuses
        ],
        "observations": [
            {
                "id": item.id,
                "source": item.source,
                "series": item.series,
                "value": item.value,
                "unit": item.unit,
                "observed_at": item.observed_at,
                "published_at": item.published_at,
                "fetched_at": item.fetched_at,
                "source_url": item.source_url,
                "quality": item.quality,
                "payload": item.payload,
            }
            for item in observations
        ],
        "calendar_events": [
            {
                "id": item.id,
                "source": item.source,
                "title": item.title,
                "country": item.country,
                "impact": item.impact,
                "scheduled_at": item.scheduled_at,
                "scheduled_date": item.scheduled_date,
                "scheduled_time": item.scheduled_time,
                "actual": item.actual,
                "forecast": item.forecast,
                "previous": item.previous,
                "fetched_at": item.fetched_at,
                "source_url": item.source_url,
            }
            for item in events
        ],
        "briefs": [
            {
                "id": item.id,
                "symbol": item.symbol,
                "bias": item.bias,
                "regime": item.regime,
                "status": item.status,
                "summary": item.summary,
                "evidence": item.evidence,
                "missing_inputs": item.missing_inputs,
                "generated_at": item.generated_at,
                "valid_until": item.valid_until,
                "model": item.model,
                "trigger_levels": item.trigger_levels,
                "invalidation": item.invalidation,
                "actionable": item.actionable,
            }
            for item in latest_by_symbol.values()
        ],
        "note": (
            "Macro briefs are cited research context only. They do not create "
            "trade alerts, levels, position sizes, or orders."
        ),
    }


@router.get("/macro-briefs")
async def list_macro_briefs(
    symbol: str = Query("XAUUSD", min_length=1, max_length=20),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    normalized_symbol = symbol.upper()
    if normalized_symbol not in SUPPORTED_SYMBOLS:
        raise HTTPException(status_code=422, detail="Unsupported macro symbol")
    briefs = (
        db.query(MacroBrief)
        .filter(MacroBrief.symbol == normalized_symbol)
        .order_by(MacroBrief.generated_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": brief.id,
            "symbol": brief.symbol,
            "bias": brief.bias,
            "regime": brief.regime,
            "status": brief.status,
            "summary": brief.summary,
            "evidence": brief.evidence,
            "missing_inputs": brief.missing_inputs,
            "generated_at": brief.generated_at,
            "valid_until": brief.valid_until,
            "model": brief.model,
            "actionable": brief.actionable,
        }
        for brief in briefs
    ]


@router.post("/macro-scan")
async def trigger_macro_scan(
    _authorized: None = Depends(require_paper_control_token),
    db: Session = Depends(get_db),
):
    """Refresh macro evidence and generate research-only briefs."""
    try:
        source_counts = await update_macro_sources(db)
        brief_count = await generate_macro_briefs(db)
    except Exception as exc:
        db.rollback()
        logger.exception("Manual macro refresh failed")
        raise HTTPException(
            status_code=502,
            detail="Macro refresh failed; inspect backend source and model status",
        ) from exc
    return {
        "source_counts": source_counts,
        "brief_count": brief_count,
        "status": "completed" if brief_count else "no_briefs_created",
        "note": "Macro briefs are research context only; no trade or order was created.",
    }


@router.get("/scheduler-status")
async def scheduler_status(db: Session = Depends(get_db)):
    """Expose the actual scheduler state and latest native-scanner run."""
    from app.tasks.scheduler import scheduler

    last_native_scan = (
        db.query(ActivityLog)
        .filter(ActivityLog.action == "native_breakout_scan")
        .order_by(ActivityLog.timestamp.desc())
        .first()
    )
    scan_details = None
    if last_native_scan and last_native_scan.details:
        try:
            scan_details = json.loads(last_native_scan.details)
        except json.JSONDecodeError:
            scan_details = {"summary": last_native_scan.details}

    return {
        "running": scheduler.running,
        "native_breakout_enabled": settings.ENABLE_NATIVE_BREAKOUT_SCANNER,
        "jobs": [
            {
                "id": job.id,
                "trigger": str(job.trigger),
                "next_run_at": (
                    job.next_run_time.isoformat()
                    if getattr(job, "next_run_time", None)
                    else None
                ),
            }
            for job in scheduler.get_jobs()
        ],
        "last_native_scan": (
            {
                "timestamp": last_native_scan.timestamp,
                "success": last_native_scan.success,
                "details": scan_details,
            }
            if last_native_scan
            else None
        ),
    }


@router.post("/native-breakout/run")
async def trigger_native_breakout_scan(
    _authorized: None = Depends(require_paper_control_token),
):
    """Manually evaluate the latest closed XAUUSD candle through the paper pipeline."""
    from app.tasks.native_breakout_tasks import run_native_breakout_scan

    return await run_native_breakout_scan(trigger="manual")


# Single source of truth for the signal lifecycle vocabulary. The outcome
# tracker writes only these values; the API rejects anything else so the
# performance summary can never be skewed by arbitrary strings.
# "cancelled" records a manual cancellation (auditable, never auto-generated)
# and is excluded from win-rate analytics alongside pending/expired.
ALLOWED_SIGNAL_OUTCOMES = {"pending", "won", "lost", "expired", "cancelled"}


@router.post("/risk-check")
async def pre_trade_risk_check(request: RiskCheckRequest, db: Session = Depends(get_db)):
    """Read-only pre-trade guard; no order placement or state mutation."""
    decision = check_pre_trade_risk(
        db,
        symbol=request.symbol.upper(),
        proposed_risk_percent=request.proposed_risk_percent,
        equity_usd=request.equity_usd,
        current_allocated_risk_percent=request.current_allocated_risk_percent,
        limits=RiskLimits(
            max_daily_loss_percent=settings.MAX_DAILY_LOSS_PERCENT,
            max_concurrent_open_risk_percent=settings.MAX_CONCURRENT_OPEN_RISK_PERCENT,
            max_open_positions_per_symbol=settings.MAX_OPEN_POSITIONS_PER_SYMBOL,
        ),
    )
    return decision.__dict__


@router.get("/performance-summary")
async def performance_summary(db: Session = Depends(get_db)):
    """Return read-only Signal lifecycle counts from PostgreSQL."""
    total_signals = db.query(func.count(Signal.id)).scalar() or 0
    pending_signals = (
        db.query(func.count(Signal.id))
        .filter(Signal.outcome == "pending")
        .scalar()
        or 0
    )
    won_signals = (
        db.query(func.count(Signal.id)).filter(Signal.outcome == "won").scalar() or 0
    )
    lost_signals = (
        db.query(func.count(Signal.id)).filter(Signal.outcome == "lost").scalar() or 0
    )
    expired_signals = (
        db.query(func.count(Signal.id))
        .filter(Signal.outcome == "expired")
        .scalar()
        or 0
    )
    cancelled_signals = (
        db.query(func.count(Signal.id))
        .filter(Signal.outcome == "cancelled")
        .scalar()
        or 0
    )
    resolved_signals = won_signals + lost_signals + expired_signals
    win_loss_total = won_signals + lost_signals
    win_rate_percent = (
        round((won_signals / win_loss_total) * 100, 2)
        if win_loss_total
        else 0.0
    )

    latest_signal_at = db.query(func.max(Signal.timestamp)).scalar()
    latest_resolved_at = (
        db.query(func.max(Signal.timestamp))
        .filter(Signal.outcome.in_(["won", "lost", "expired"]))
        .scalar()
    )

    return {
        "total_signals": total_signals,
        "pending_signals": pending_signals,
        "resolved_signals": resolved_signals,
        "won_signals": won_signals,
        "lost_signals": lost_signals,
        "expired_signals": expired_signals,
        "cancelled_signals": cancelled_signals,
        "win_rate_percent": win_rate_percent,
        "latest_signal_at": latest_signal_at,
        "latest_resolved_at": latest_resolved_at,
        "note": "Informational only. Not a backtest or investment recommendation.",
    }


@router.get("/scan-status")
async def scan_status(db: Session = Depends(get_db)):
    """Return the latest SMC scan and recent scan summaries for diagnostics."""
    last_run = (
        db.query(ActivityLog)
        .filter(ActivityLog.action == "smc_scan")
        .order_by(ActivityLog.timestamp.desc())
        .first()
    )
    last_signal_at = db.query(func.max(Signal.timestamp)).scalar()
    recent_runs = (
        db.query(ActivityLog)
        .filter(ActivityLog.action == "smc_scan")
        .order_by(ActivityLog.timestamp.desc())
        .limit(10)
        .all()
    )
    last_outcome_check = (
        db.query(ActivityLog)
        .filter(ActivityLog.action == "signal_outcome_check")
        .order_by(ActivityLog.timestamp.desc())
        .first()
    )
    return {
        "last_run_at": last_run.timestamp if last_run else None,
        "last_signals_created_at": last_signal_at,
        "last_outcome_check_at": last_outcome_check.timestamp if last_outcome_check else None,
        "recent_runs": [
            {
                "timestamp": run.timestamp,
                "details": run.details,
                "success": run.success,
            }
            for run in recent_runs
        ],
    }


@router.post("/run")
async def run_trading_scan(db: Session = Depends(get_db)):
    """Manually trigger a trading analysis scan (alerts-only, paper-trading)."""
    from app.tasks.trading_tasks import run_trading_analysis

    await run_trading_analysis()
    return {"message": "Trading scan triggered successfully"}


@router.get("/signals", response_model=List[SignalResponse])
async def list_signals(
    symbol: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(Signal)
    if symbol:
        query = query.filter(Signal.symbol == symbol.upper())
    if outcome:
        query = query.filter(Signal.outcome == outcome)
    return query.order_by(Signal.timestamp.desc()).all()


@router.get("/signals/{signal_id}", response_model=SignalResponse)
async def get_signal(signal_id: int, db: Session = Depends(get_db)):
    signal = db.query(Signal).filter(Signal.id == signal_id).first()
    if not signal:
        raise HTTPException(status_code=404, detail="Signal not found")
    return signal


@router.post("/signals", response_model=SignalResponse)
async def create_signal(signal: SignalCreate, db: Session = Depends(get_db)):
    # Duplicate guard: an identical still-open alert (same symbol, direction,
    # entry, stop and target) is already recorded. Resolved duplicates are
    # allowed so repeated setups remain auditable.
    duplicate = (
        db.query(Signal)
        .filter(
            Signal.symbol == signal.symbol,
            Signal.signal_type == signal.signal_type,
            Signal.entry == signal.entry,
            Signal.stop_loss == signal.stop_loss,
            Signal.take_profit == signal.take_profit,
            Signal.outcome == "pending",
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail=f"An identical pending signal already exists (signal_id={duplicate.id})",
        )
    db_signal = Signal(**signal.model_dump())
    db.add(db_signal)
    db.commit()
    db.refresh(db_signal)
    logger.info(
        "signal_created signal_id=%s symbol=%s type=%s entry=%s stop=%s target=%s",
        db_signal.id, db_signal.symbol, db_signal.signal_type,
        db_signal.entry, db_signal.stop_loss, db_signal.take_profit,
    )
    return db_signal


@router.put("/signals/{signal_id}", response_model=SignalResponse)
async def update_signal(
    signal_id: int,
    outcome: str = Query(..., description="New outcome: pending | won | lost | expired"),
    db: Session = Depends(get_db),
):
    outcome = outcome.strip().lower()
    if outcome not in ALLOWED_SIGNAL_OUTCOMES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid outcome '{outcome}'. Allowed: {', '.join(sorted(ALLOWED_SIGNAL_OUTCOMES))}",
        )
    signal = db.query(Signal).filter(Signal.id == signal_id).first()
    if not signal:
        raise HTTPException(status_code=404, detail="Signal not found")
    previous = signal.outcome
    signal.outcome = outcome
    db.commit()
    db.refresh(signal)
    if previous != outcome:
        logger.info(
            "signal_outcome_updated signal_id=%s previous=%s new=%s",
            signal_id,
            previous,
            outcome,
        )
    return signal


@router.get("/trades", response_model=List[TradeResponse])
async def list_trades(symbol: Optional[str] = Query(None), db: Session = Depends(get_db)):
    query = db.query(Trade)
    if symbol:
        query = query.filter(Trade.symbol == symbol)
    return query.order_by(Trade.timestamp.desc()).all()


@router.get("/trades/{trade_id}", response_model=TradeResponse)
async def get_trade(trade_id: int, db: Session = Depends(get_db)):
    trade = db.query(Trade).filter(Trade.id == trade_id).first()
    if not trade:
        raise HTTPException(status_code=404, detail="Trade not found")
    return trade


@router.post("/trades", response_model=TradeResponse)
async def create_trade(trade: TradeCreate, db: Session = Depends(get_db)):
    db_trade = Trade(**trade.model_dump())
    db.add(db_trade)
    db.commit()
    db.refresh(db_trade)
    return db_trade


@router.get("/analysis/{symbol}")
async def analyze_symbol(symbol: str, timeframe: str = Query("15m")):
    """Run SMC analysis for a symbol (alerts-only, no trading)."""
    result = await generate_signal(symbol.upper())
    if result is None:
        return {"symbol": symbol, "error": "Could not fetch market data"}
    return result


@router.get("/backtest/latest-report/{symbol}/{strategy}")
async def get_latest_backtest_report(symbol: str, strategy: str):
    """Return the latest backtest report and Monte Carlo plot path for a strategy."""
    reports_dir = Path(__file__).resolve().parents[1] / "reports"
    pattern = f"backtest_{symbol.upper()}_{strategy}_*.json"
    files = sorted(reports_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise HTTPException(status_code=404, detail="No backtest report found")
    latest = files[0]
    report = json.loads(latest.read_text())
    png_path = report.get("meta", {}).get("monte_carlo_png")
    png_url = None
    if png_path and Path(png_path).exists():
        png_url = f"/api/trading/backtest/png/{Path(png_path).name}"
    return {
        "report": report,
        "report_path": str(latest),
        "monte_carlo_png": png_url,
        "png_available": bool(png_url),
    }


@router.get("/backtest/png/{filename}")
async def get_backtest_png(filename: str):
    """Serve a Monte Carlo equity curve PNG."""
    reports_dir = Path(__file__).resolve().parents[1] / "reports"
    png_path = reports_dir / filename
    if not png_path.exists():
        raise HTTPException(status_code=404, detail="PNG not found")
    return FileResponse(str(png_path), media_type="image/png")


@router.get("/backtest")
async def run_backtest(
    symbol: str = Query(...),
    start: str = Query(...),
    end: str = Query(...),
):
    return {"symbol": symbol, "start": start, "end": end, "status": "not implemented"}


@router.post("/backtest")
async def run_historical_backtest(request: BacktestRequest):
    """Run an in-memory, read-only historical simulation."""
    try:
        data = {}
        for symbol in request.symbols:
            candles = await get_ohlc(symbol, request.timeframe)
            if candles is None or candles.empty:
                return {"error": f"No market data available for {symbol}"}
            data[symbol] = candles
        config = BacktestConfig(**request.model_dump())
        instrument_profiles = None
        try:
            from app.models.instrument_profile import load_instrument_profiles
            instrument_profiles = {s: load_instrument_profiles()[s] for s in request.symbols if s.upper() in load_instrument_profiles()}
        except Exception:
            pass
        return run_backtest_engine(data, config, instrument_profiles=instrument_profiles)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        raise HTTPException(status_code=502, detail="Historical market data could not be processed safely")


@router.get("/paper-trade")
async def paper_trade_performance(db: Session = Depends(get_db)):
    """Return read-only performance for the simulated paper ledger."""
    closed = db.query(PaperTrade).filter(PaperTrade.status == "closed").all()
    open_count = (
        db.query(func.count(PaperTrade.id))
        .filter(PaperTrade.status == "open")
        .scalar()
        or 0
    )
    wins = sum(1 for trade in closed if float(trade.net_pnl or 0.0) > 0)
    losses = sum(1 for trade in closed if float(trade.net_pnl or 0.0) < 0)
    net_pnl = sum(float(trade.net_pnl or 0.0) for trade in closed)
    decisive = wins + losses
    config = db.query(PaperRiskConfig).filter(PaperRiskConfig.id == 1).one_or_none()
    starting_balance = (
        config.starting_balance if config else settings.PAPER_STARTING_BALANCE
    )
    return {
        "mode": "paper_only",
        "live_orders_enabled": False,
        "open_trades": open_count,
        "closed_trades": len(closed),
        "wins": wins,
        "losses": losses,
        "win_rate_percent": round(wins / decisive * 100, 2) if decisive else 0.0,
        "net_pnl": round(net_pnl, 2),
        "starting_balance": starting_balance,
        "current_equity": round(starting_balance + net_pnl, 2),
    }


@router.get("/paper-trades")
async def list_paper_trades(
    status: Optional[str] = Query(None, pattern="^(pending|open|closed)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(PaperTrade)
    if status:
        query = query.filter(PaperTrade.status == status)
    total = query.count()
    trades = (
        query.order_by(PaperTrade.created_at.desc(), PaperTrade.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "items": [_paper_trade_payload(trade) for trade in trades],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("/paper-trades/sync")
async def sync_paper_trades(
    _authorized: None = Depends(require_paper_control_token),
    db: Session = Depends(get_db),
):
    """Check open paper positions against newer candles and record reached exits."""
    return await update_open_paper_trades(db)


@router.post("/paper-trades/{trade_id}/close")
async def close_paper_trade(
    trade_id: int,
    request: PaperTradeManualClose,
    _authorized: None = Depends(require_paper_control_token),
    db: Session = Depends(get_db),
):
    trade = (
        db.query(PaperTrade)
        .filter(PaperTrade.id == trade_id)
        .with_for_update()
        .one_or_none()
    )
    if trade is None:
        raise HTTPException(status_code=404, detail="Paper trade not found")
    if trade.status != "open" or trade.actual_fill is None:
        raise HTTPException(
            status_code=409,
            detail="Only open paper trades with a confirmed fill can be closed",
        )
    close_paper_trade_manually(trade, request.exit_price)
    db.commit()
    db.refresh(trade)
    return _paper_trade_payload(trade)


@router.get("/price/{symbol}")
async def get_symbol_price(symbol: str):
    """Get current price for a symbol (alerts-only)."""
    price = await get_price(symbol.upper())
    if price is None:
        return {"symbol": symbol, "error": "Could not fetch price"}
    return {"symbol": symbol, "price": price}


@router.get("/ohlc/{symbol}")
async def get_symbol_ohlc(symbol: str, timeframe: str = Query("15m")):
    """Get OHLC candles for a symbol (Kraken for crypto, Yahoo for XAU/EUR)."""
    df = await get_ohlc(symbol.upper(), timeframe=timeframe)
    if df is None or df.empty:
        return {"symbol": symbol, "timeframe": timeframe, "error": "Could not fetch OHLC data"}
    candles = [
        {
            "timestamp": str(row.get("datetime", idx)),
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
            "volume": float(row["volume"]),
        }
        for idx, row in df.iterrows()
    ]
    return {"symbol": symbol.upper(), "timeframe": timeframe, "count": len(candles), "candles": candles}