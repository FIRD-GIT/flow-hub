"""Evaluate pending alerts against subsequent 15-minute candles.

This service is analytics-only. It never places orders or accesses an exchange
account. If a candle touches both the stop and target, the conservative rule is
to mark the signal ``lost`` because candle ordering is unknown.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable

from sqlalchemy.orm import Session

from app.models.signal import Signal
from app.services.trading_bot import get_ohlc

logger = logging.getLogger("flow.trading.outcomes")
OUTCOME_LIFETIME = timedelta(hours=24)


def _naive_utc(value: Any) -> datetime:
    """Normalize pandas/Python timestamps for comparison with DB timestamps."""
    timestamp = value.to_pydatetime() if hasattr(value, "to_pydatetime") else value
    if timestamp.tzinfo is not None:
        timestamp = timestamp.astimezone(timezone.utc).replace(tzinfo=None)
    return timestamp


def _candle_timestamp(index: Any, row: Any) -> datetime:
    value = row.get("datetime", index) if hasattr(row, "get") else index
    return _naive_utc(value)


def _evaluate_signal(signal: Signal, candles: Iterable[Any]) -> str | None:
    """Return a new outcome, or None when the signal remains pending."""
    is_long = signal.signal_type == "long"
    expiry = _naive_utc(signal.timestamp) + OUTCOME_LIFETIME

    latest_candle_at = None
    for index, candle in candles:
        candle_at = _candle_timestamp(index, candle)
        if candle_at <= _naive_utc(signal.timestamp):
            continue

        latest_candle_at = candle_at
        high = float(candle["high"])
        low = float(candle["low"])
        target_hit = high >= signal.take_profit if is_long else low <= signal.take_profit
        stop_hit = low <= signal.stop_loss if is_long else high >= signal.stop_loss

        if target_hit and stop_hit:
            logger.warning(
                "Ambiguous candle for signal %s: both stop_loss and take_profit "
                "were touched; applying conservative lost outcome.",
                signal.id,
            )
            return "lost"
        if stop_hit:
            return "lost"
        if target_hit:
            return "won"

    if latest_candle_at is not None and latest_candle_at >= expiry:
        return "expired"
    return None


async def update_pending_signal_outcomes(db: Session) -> Dict[str, int]:
    """Update all pending signals using one 15m fetch per symbol."""
    pending = (
        db.query(Signal)
        .filter(Signal.outcome == "pending")
        .order_by(Signal.timestamp.asc())
        .all()
    )
    summary = {
        "pending_checked": len(pending),
        "won": 0,
        "lost": 0,
        "expired": 0,
        "ambiguous": 0,
        "errors": 0,
    }
    candles_by_symbol: Dict[str, Any] = {}

    for symbol in {signal.symbol for signal in pending}:
        try:
            candles_by_symbol[symbol] = await get_ohlc(symbol, "15m")
            logger.info("Outcome data fetched for %s", symbol)
        except Exception:
            summary["errors"] += 1
            candles_by_symbol[symbol] = None
            logger.exception("Failed to fetch outcome data for %s", symbol)

    for signal in pending:
        candles = candles_by_symbol.get(signal.symbol)
        if candles is None or getattr(candles, "empty", False):
            continue
        try:
            outcome = _evaluate_signal(signal, candles.iterrows())
            if outcome is None:
                continue
            signal.outcome = outcome
            summary[outcome] += 1
            if outcome == "lost":
                # The evaluator logs the ambiguous case; this counter is kept
                # separate for callers that want aggregate observability.
                both_hit = any(
                    _candle_timestamp(index, row) > _naive_utc(signal.timestamp)
                    and (float(row["high"]) >= signal.take_profit if signal.signal_type == "long" else float(row["low"]) <= signal.take_profit)
                    and (float(row["low"]) <= signal.stop_loss if signal.signal_type == "long" else float(row["high"]) >= signal.stop_loss)
                    for index, row in candles.iterrows()
                )
                summary["ambiguous"] += int(both_hit)
            logger.info("Signal %s outcome updated to %s", signal.id, outcome)
        except Exception:
            summary["errors"] += 1
            logger.exception("Failed to evaluate signal %s", signal.id)

    db.commit()
    logger.info(
        "Signal outcome check complete: pending_checked=%d won=%d lost=%d "
        "expired=%d ambiguous=%d errors=%d",
        summary["pending_checked"], summary["won"], summary["lost"],
        summary["expired"], summary["ambiguous"], summary["errors"],
    )
    return summary