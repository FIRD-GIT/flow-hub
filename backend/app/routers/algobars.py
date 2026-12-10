"""Authenticated AlgoBars alert ingestion and paper-risk controls."""
import hashlib
import json
import logging
import math
import secrets
from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.macro import MacroBrief
from app.models.paper_account_day import PaperAccountDay
from app.models.paper_risk_config import PaperRiskConfig
from app.models.paper_trade import PaperTrade
from app.services.telegram_notifier import (
    send_paper_trade_in_thread,
    send_test_notification,
)

logger = logging.getLogger("flow.trading.algobars")
router = APIRouter(prefix="/api/trading", tags=["trading"])

SUPPORTED_SYMBOLS = {"BTCUSD", "ETHUSD", "XAUUSD", "EURUSD", "NDQ", "US30"}
SYMBOL_ALIASES = {
    "BTC/USD": "BTCUSD",
    "ETH/USD": "ETHUSD",
    "XAU/USD": "XAUUSD",
    "EUR/USD": "EURUSD",
    "US30_USD": "US30",
    "NAS100": "NDQ",
    "NASDAQ100": "NDQ",
}
SUPPORTED_TIMEFRAMES = {"1m", "5m", "15m", "30m", "1h", "4h", "1d"}
MIN_RISK_PCT = 0.0025
MAX_RISK_PCT = 0.025


class AlgoBarsAlert(BaseModel):
    model_config = ConfigDict(extra="ignore")

    symbol: str = Field(min_length=1, max_length=20)
    direction: str = Field(min_length=1, max_length=10)
    price: float = Field(gt=0, allow_inf_nan=False)
    stop_loss: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    invalidation: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    take_profit: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    timeframe: str = Field(min_length=2, max_length=10)
    setup: str = Field(min_length=1, max_length=50)
    risk_pct: float | None = Field(default=None, allow_inf_nan=False)
    size: float | None = Field(default=None, gt=0, le=1_000_000_000, allow_inf_nan=False)
    contract_multiplier: float | None = Field(
        default=None, gt=0, le=1_000_000, allow_inf_nan=False
    )
    event_id: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def require_stop(self):
        if self.stop_loss is None and self.invalidation is None:
            raise ValueError("stop_loss or invalidation is required")
        if (
            self.stop_loss is not None
            and self.invalidation is not None
            and self.stop_loss != self.invalidation
        ):
            raise ValueError("stop_loss and invalidation must match when both are supplied")
        return self


class PaperRiskConfigPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk_pct: float | None = Field(default=None, ge=MIN_RISK_PCT, le=MAX_RISK_PCT)
    starting_balance: float | None = Field(default=None, gt=0, le=1_000_000_000)
    max_daily_losses: int | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="before")
    @classmethod
    def reject_null_values(cls, values):
        if isinstance(values, dict) and any(value is None for value in values.values()):
            raise ValueError("Risk settings cannot be null")
        return values


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _normalize_symbol(value: str) -> str:
    symbol = value.strip().upper()
    symbol = SYMBOL_ALIASES.get(symbol, symbol.replace("/", "").replace("-", ""))
    if symbol not in SUPPORTED_SYMBOLS:
        raise HTTPException(status_code=422, detail="Unsupported AlgoBars symbol")
    return symbol


def _normalize_direction(value: str) -> str:
    direction = value.strip().lower()
    if direction in {"long", "buy"}:
        return "long"
    if direction in {"short", "sell"}:
        return "short"
    raise HTTPException(status_code=422, detail="direction must be LONG/BUY or SHORT/SELL")


def _risk_config(db: Session) -> PaperRiskConfig:
    config = (
        db.query(PaperRiskConfig)
        .filter(PaperRiskConfig.id == 1)
        .with_for_update()
        .one_or_none()
    )
    if config is None:
        config = PaperRiskConfig(
            id=1,
            risk_pct=settings.PAPER_RISK_PCT,
            starting_balance=settings.PAPER_STARTING_BALANCE,
            max_daily_losses=settings.MAX_DAILY_LOSSES,
        )
        db.add(config)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            config = (
                db.query(PaperRiskConfig)
                .filter(PaperRiskConfig.id == 1)
                .with_for_update()
                .one_or_none()
            )
            if config is None:
                raise
    return config


def _require_secret(expected: str, supplied: str | None, name: str) -> None:
    if not expected:
        raise HTTPException(status_code=503, detail=f"{name} is not configured")
    if supplied is None or not secrets.compare_digest(expected, supplied):
        raise HTTPException(status_code=401, detail="Invalid webhook credentials")


def _event_key(alert: AlgoBarsAlert) -> str:
    if alert.event_id:
        identity = f"algobars:{alert.event_id}"
    else:
        identity = json.dumps(
            alert.model_dump(mode="json", exclude_none=True),
            sort_keys=True,
            separators=(",", ":"),
        )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def _daily_loss_count(db: Session, day_start: datetime, day_end: datetime) -> int:
    return (
        db.query(func.count(PaperTrade.id))
        .filter(
            PaperTrade.status == "closed",
            PaperTrade.exit_timestamp >= day_start,
            PaperTrade.exit_timestamp < day_end,
            PaperTrade.net_pnl < 0,
        )
        .scalar()
        or 0
    )


def _current_paper_equity(db: Session, starting_balance: float) -> float:
    realized_pnl = (
        db.query(func.coalesce(func.sum(PaperTrade.net_pnl), 0.0))
        .filter(PaperTrade.status == "closed")
        .scalar()
        or 0.0
    )
    return float(starting_balance) + float(realized_pnl)


def _ensure_daily_snapshot(
    db: Session,
    *,
    today,
    day_start: datetime,
    starting_balance: float,
) -> None:
    snapshot = db.query(PaperAccountDay).filter(PaperAccountDay.day == today).one_or_none()
    if snapshot is not None:
        return
    prior_pnl = (
        db.query(func.coalesce(func.sum(PaperTrade.net_pnl), 0.0))
        .filter(
            PaperTrade.status == "closed",
            PaperTrade.exit_timestamp < day_start,
        )
        .scalar()
        or 0.0
    )
    snapshot = PaperAccountDay(
        day=today,
        starting_nav=float(starting_balance) + float(prior_pnl),
    )
    try:
        with db.begin_nested():
            db.add(snapshot)
            db.flush()
    except IntegrityError:
        snapshot = db.query(PaperAccountDay).filter(PaperAccountDay.day == today).one_or_none()
        if snapshot is None:
            raise


def _aligned_macro_brief(db: Session, symbol: str, direction: str) -> MacroBrief | None:
    brief = (
        db.query(MacroBrief)
        .filter(MacroBrief.symbol == symbol)
        .order_by(MacroBrief.generated_at.desc())
        .first()
    )
    if brief is None or brief.status != "watch":
        return None
    now = datetime.now(timezone.utc)
    if _utc(brief.generated_at) > now or _utc(brief.valid_until) <= now:
        return None
    expected_bias = "bullish" if direction == "long" else "bearish"
    if brief.bias != expected_bias:
        return None
    return brief


@router.post("/algobars-webhook", status_code=202)
def receive_algobars_alert(
    alert: AlgoBarsAlert,
    db: Session = Depends(get_db),
    x_flowhub_webhook_secret: str | None = Header(default=None),
):
    """Record macro-aligned AlgoBars alerts as simulated trades; never places orders."""
    _require_secret(
        settings.ALGOBARS_WEBHOOK_SECRET,
        x_flowhub_webhook_secret,
        "ALGOBARS_WEBHOOK_SECRET",
    )
    return process_algobars_alert(alert, db)


def process_algobars_alert(alert: AlgoBarsAlert, db: Session):
    """Apply the shared macro filter, paper sizing, ledger, and notification path."""
    symbol = _normalize_symbol(alert.symbol)
    direction = _normalize_direction(alert.direction)
    timeframe = alert.timeframe.strip().lower()
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise HTTPException(status_code=422, detail="Unsupported timeframe")
    if timeframe == "4h" and symbol not in {"BTCUSD", "ETHUSD"}:
        raise HTTPException(
            status_code=422,
            detail="4h outcome candles are only available for crypto symbols",
        )

    setup = alert.setup.strip()
    if not setup or any(not character.isprintable() for character in setup):
        raise HTTPException(status_code=422, detail="setup must be printable text")

    stop = alert.stop_loss if alert.stop_loss is not None else alert.invalidation
    if direction == "long" and stop >= alert.price:
        raise HTTPException(status_code=422, detail="LONG stop_loss must be below price")
    if direction == "short" and stop <= alert.price:
        raise HTTPException(status_code=422, detail="SHORT stop_loss must be above price")

    risk_distance = abs(alert.price - stop)
    if not math.isfinite(risk_distance) or risk_distance <= 0:
        raise HTTPException(status_code=422, detail="Invalid stop distance")
    target = alert.take_profit
    if target is None:
        target = alert.price + 2 * risk_distance if direction == "long" else alert.price - 2 * risk_distance
    if not math.isfinite(target):
        raise HTTPException(status_code=422, detail="Calculated take_profit must be finite")
    if direction == "long" and target <= alert.price:
        raise HTTPException(status_code=422, detail="LONG take_profit must be above price")
    if direction == "short" and target >= alert.price:
        raise HTTPException(status_code=422, detail="SHORT take_profit must be below price")

    event_key = _event_key(alert)
    existing = (
        db.query(PaperTrade)
        .filter(PaperTrade.source_event_id == event_key)
        .one_or_none()
    )
    if existing is not None:
        return {
            "accepted": True,
            "status": "duplicate",
            "paper_trade_id": existing.id,
            "prop_eligible": existing.prop_eligible,
        }

    brief = _aligned_macro_brief(db, symbol, direction)
    if brief is None:
        return {
            "accepted": True,
            "status": "filtered",
            "reason": "no_fresh_aligned_macro_brief",
            "paper_trade_id": None,
        }

    config = _risk_config(db)
    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)
    day_start = datetime.combine(now.date(), time.min)
    day_end = datetime.combine(now.date() + timedelta(days=1), time.min)
    losses_today = _daily_loss_count(db, day_start, day_end)
    prop_eligible = losses_today < config.max_daily_losses
    prop_tag = (
        "TAKE TRADE"
        if prop_eligible
        else "PAPER DATA ONLY — DAILY PROP LOSS LIMIT REACHED"
    )

    equity = _current_paper_equity(db, config.starting_balance)
    if not math.isfinite(equity) or equity <= 0:
        raise HTTPException(status_code=409, detail="Paper account equity is not positive")

    risk_pct = alert.risk_pct if alert.risk_pct is not None else config.risk_pct
    if not math.isfinite(risk_pct):
        raise HTTPException(status_code=422, detail="risk_pct must be finite")
    risk_pct = min(MAX_RISK_PCT, max(MIN_RISK_PCT, float(risk_pct)))
    contract_multiplier = (
        alert.contract_multiplier
        if alert.contract_multiplier is not None
        else settings.PAPER_DEFAULT_CONTRACT_MULTIPLIER
    )
    if not math.isfinite(contract_multiplier) or contract_multiplier <= 0:
        raise HTTPException(status_code=422, detail="contract_multiplier must be positive")

    if alert.size is None:
        size = round(
            (equity * risk_pct) / (risk_distance * contract_multiplier),
            4,
        )
    else:
        size = round(float(alert.size), 4)
    if not math.isfinite(size) or size <= 0:
        raise HTTPException(status_code=422, detail="Calculated paper size must be positive")

    risk_amount = risk_distance * size * contract_multiplier
    if not math.isfinite(risk_amount):
        raise HTTPException(status_code=422, detail="Calculated paper risk must be finite")
    actual_risk_pct = risk_amount / equity
    if not math.isfinite(actual_risk_pct) or actual_risk_pct > MAX_RISK_PCT:
        raise HTTPException(
            status_code=422,
            detail="Paper size exceeds the maximum 2.5% risk limit",
        )
    risk_pct = actual_risk_pct
    _ensure_daily_snapshot(
        db,
        today=now.date(),
        day_start=day_start,
        starting_balance=config.starting_balance,
    )
    paper_trade = PaperTrade(
        strategy_name=f"AlgoBars: {symbol} {setup}"[:50],
        symbol=symbol,
        side=direction,
        requested_entry=float(alert.price),
        requested_target=float(target),
        actual_fill=float(alert.price),
        fill_timestamp=now_naive,
        requested_stop=float(stop),
        size=size,
        contract_multiplier=float(contract_multiplier),
        risk_pct=risk_pct,
        risk_amount=risk_amount,
        macro_bias=brief.bias,
        timeframe=timeframe,
        source_setup=setup,
        source_event_id=event_key,
        prop_eligible=prop_eligible,
        prop_tag=prop_tag,
        status="open",
    )
    db.add(paper_trade)
    try:
        db.commit()
        db.refresh(paper_trade)
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(PaperTrade)
            .filter(PaperTrade.source_event_id == event_key)
            .one_or_none()
        )
        if existing is None:
            raise HTTPException(status_code=409, detail="Paper trade conflicts with an existing record")
        return {
            "accepted": True,
            "status": "duplicate",
            "paper_trade_id": existing.id,
            "prop_eligible": existing.prop_eligible,
        }

    logger.info(
        "algobars_paper_trade_recorded trade_id=%d symbol=%s side=%s macro_bias=%s prop_eligible=%s",
        paper_trade.id,
        symbol,
        direction,
        brief.bias,
        prop_eligible,
    )
    send_paper_trade_in_thread(paper_trade.id)
    return {
        "accepted": True,
        "status": "paper_trade_recorded",
        "paper_trade_id": paper_trade.id,
        "macro_bias": brief.bias,
        "entry": paper_trade.requested_entry,
        "stop_loss": paper_trade.requested_stop,
        "take_profit": paper_trade.requested_target,
        "size": paper_trade.size,
        "risk_pct": paper_trade.risk_pct,
        "risk_amount": paper_trade.risk_amount,
        "prop_eligible": paper_trade.prop_eligible,
        "prop_tag": paper_trade.prop_tag,
    }


def _require_risk_config_token(supplied: str | None) -> None:
    _require_secret(
        settings.PAPER_RISK_CONFIG_TOKEN,
        supplied,
        "PAPER_RISK_CONFIG_TOKEN",
    )


@router.get("/risk-config")
def read_paper_risk_config(
    db: Session = Depends(get_db),
    x_paper_risk_token: str | None = Header(default=None),
):
    _require_risk_config_token(x_paper_risk_token)
    config = _risk_config(db)
    db.commit()
    return {
        "risk_pct": config.risk_pct,
        "starting_balance": config.starting_balance,
        "max_daily_losses": config.max_daily_losses,
        "updated_at": config.updated_at,
    }


@router.patch("/risk-config")
def update_paper_risk_config(
    patch: PaperRiskConfigPatch,
    db: Session = Depends(get_db),
    x_paper_risk_token: str | None = Header(default=None),
):
    _require_risk_config_token(x_paper_risk_token)
    changes = patch.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one risk setting is required")

    config = _risk_config(db)
    for key, value in changes.items():
        if value is not None:
            setattr(config, key, value)
    db.commit()
    db.refresh(config)
    logger.info("paper_risk_config_updated fields=%s", ",".join(sorted(changes)))
    return {
        "risk_pct": config.risk_pct,
        "starting_balance": config.starting_balance,
        "max_daily_losses": config.max_daily_losses,
        "updated_at": config.updated_at,
    }


@router.post("/telegram/test")
def send_telegram_test(
    x_paper_risk_token: str | None = Header(default=None),
):
    """Send an explicitly requested, non-trading Telegram delivery test."""
    _require_risk_config_token(x_paper_risk_token)
    if not settings.TELEGRAM_BOT_TOKEN or not settings.TELEGRAM_CHAT_ID:
        raise HTTPException(
            status_code=503,
            detail="Telegram bot and chat must be configured on the backend",
        )
    if not send_test_notification():
        raise HTTPException(
            status_code=502,
            detail="Telegram delivery failed; inspect backend logs",
        )
    return {"status": "sent", "message": "Test alert delivered"}
