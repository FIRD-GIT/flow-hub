"""Signal emitter — writes C2 strategy signals to the database."""

import logging
from datetime import datetime
from typing import List

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.signal import Signal

log = logging.getLogger("c2_signal")


def emit_signal(
    symbol: str,
    strategy: str,
    side: str,
    entry: float,
    stop: float,
    size: float,
    confidence: float,
    reasons: List[str],
) -> int:
    """Emit a C2 signal record to the signals table.

    Args:
        symbol: Trading instrument code (e.g., "US30_USD")
        strategy: Strategy name (e.g., "C2")
        side: Signal direction — "long" or "short"
        entry: Entry price
        stop: Stop-loss price
        size: Position size (units)
        confidence: Confidence score [0.0, 1.0]
        reasons: List of reason strings for the signal

    Returns:
        The created Signal.id (int)
    """
    db: Session = SessionLocal()
    try:
        # Normalize side to signal_type vocabulary
        signal_type = side if side in ("long", "short") else "long"

        signal = Signal(
            symbol=symbol,
            signal_type=signal_type,
            entry=float(entry),
            stop_loss=float(stop),
            take_profit=None,  # Client decides; left null per spec
            confidence=float(confidence),
            outcome="pending",
            strategy_name=strategy,
            reasons=reasons if reasons else None,
            timestamp=datetime.utcnow(),
        )
        db.add(signal)
        db.commit()
        db.refresh(signal)
        log.info(
            "emit_signal: id=%s %s %s entry=%.2f stop=%.2f confidence=%.2f",
            signal.id, symbol, signal_type, entry, stop, confidence
        )
        return int(signal.id)
    finally:
        db.close()
