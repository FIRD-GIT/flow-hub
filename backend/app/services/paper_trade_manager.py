"""Close paper-ledger positions when available OHLC reaches their stop or target."""
import logging
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy.orm import Session

from app.models.paper_trade import PaperTrade
from app.services.trading_bot import get_ohlc

logger = logging.getLogger("flow.trading.paper")


def _naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _exit_for_bar(
    *,
    side: str,
    open_price: float,
    high: float,
    low: float,
    stop: float,
    target: float | None,
) -> tuple[float, str] | None:
    if side == "long":
        if low <= stop:
            return min(open_price, stop), "stop_loss"
        if target is not None and high >= target:
            return target, "take_profit"
    else:
        if high >= stop:
            return max(open_price, stop), "stop_loss"
        if target is not None and low <= target:
            return target, "take_profit"
    return None


def close_paper_trade_manually(trade: PaperTrade, exit_price: float) -> None:
    """Settle an open simulated position at a user-supplied exit price."""
    if trade.side not in {"long", "short"}:
        raise ValueError("Paper trade side must be long or short")
    if trade.actual_fill is None:
        raise ValueError("Paper trade has no confirmed fill")

    entry_price = float(trade.actual_fill)
    sign = 1.0 if trade.side == "long" else -1.0
    gross_pnl = (
        (float(exit_price) - entry_price)
        * sign
        * float(trade.size)
        * float(trade.contract_multiplier or 1.0)
    )
    fees = sum(
        float(value or 0.0)
        for value in (
            trade.financing,
            trade.commission,
            trade.guaranteed_execution_fee,
        )
    )
    trade.exit_price = float(exit_price)
    trade.exit_timestamp = datetime.now(timezone.utc).replace(tzinfo=None)
    trade.exit_reason = "manual"
    trade.gross_pnl = gross_pnl
    trade.net_pnl = gross_pnl - fees
    trade.status = "closed"
    logger.info(
        "paper_trade_manually_closed trade_id=%d net_pnl=%.4f",
        trade.id,
        trade.net_pnl,
    )


async def update_open_paper_trades(db: Session) -> dict[str, int]:
    trades = db.query(PaperTrade).filter(PaperTrade.status == "open").all()
    groups: dict[tuple[str, str], list[PaperTrade]] = {}
    for trade in trades:
        key = (trade.symbol, trade.timeframe or "15m")
        groups.setdefault(key, []).append(trade)

    closed_count = 0
    for (symbol, timeframe), group in groups.items():
        candles = await get_ohlc(symbol, timeframe)
        if candles is None or candles.empty:
            logger.warning(
                "paper_trade_update_no_candles symbol=%s timeframe=%s",
                symbol,
                timeframe,
            )
            continue

        for trade in group:
            fill_time = trade.fill_timestamp or trade.created_at
            if fill_time is None or trade.actual_fill is None:
                logger.warning("paper_trade_missing_fill trade_id=%d", trade.id)
                continue
            fill_time = _naive_utc(fill_time)
            for bar_time, bar in candles.iterrows():
                timestamp = pd.Timestamp(bar_time)
                if timestamp.tzinfo is not None:
                    timestamp = timestamp.tz_convert("UTC").tz_localize(None)
                if timestamp.to_pydatetime() <= fill_time:
                    continue
                outcome = _exit_for_bar(
                    side=trade.side,
                    open_price=float(bar["open"]),
                    high=float(bar["high"]),
                    low=float(bar["low"]),
                    stop=float(trade.requested_stop),
                    target=(
                        float(trade.requested_target)
                        if trade.requested_target is not None
                        else None
                    ),
                )
                if outcome is None:
                    continue
                exit_price, reason = outcome
                entry_price = float(trade.actual_fill)
                sign = 1.0 if trade.side == "long" else -1.0
                gross_pnl = (
                    (exit_price - entry_price)
                    * sign
                    * float(trade.size)
                    * float(trade.contract_multiplier or 1.0)
                )
                fees = sum(
                    float(value or 0.0)
                    for value in (
                        trade.financing,
                        trade.commission,
                        trade.guaranteed_execution_fee,
                    )
                )
                trade.exit_price = exit_price
                trade.exit_timestamp = timestamp.to_pydatetime()
                trade.exit_reason = reason
                trade.gross_pnl = gross_pnl
                trade.net_pnl = gross_pnl - fees
                trade.status = "closed"
                closed_count += 1
                logger.info(
                    "paper_trade_closed trade_id=%d reason=%s net_pnl=%.4f",
                    trade.id,
                    reason,
                    trade.net_pnl,
                )
                break

    if closed_count:
        db.commit()
    return {"open_checked": len(trades), "closed": closed_count}
