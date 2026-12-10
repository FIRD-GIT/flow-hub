"""Optional scheduled XAUUSD breakout scan; paper-trading only."""

import logging

from app.database import SessionLocal
from app.routers.algobars import AlgoBarsAlert, process_algobars_alert
from app.services.native_breakout_scanner import detect_latest_breakout
from app.services.trading_bot import get_ohlc

logger = logging.getLogger("flow.trading.native_breakout")


async def run_native_breakout_scan():
    """Scan the newest closed XAUUSD 15m candle and submit any signal."""
    try:
        frame = await get_ohlc("XAUUSD", "15m")
        signal = detect_latest_breakout(frame)
    except Exception:
        logger.exception("Native XAUUSD breakout scan failed while fetching or evaluating candles")
        raise
    if signal is None:
        logger.info("Native XAUUSD breakout scan found no eligible closed-candle signal")
        return None

    event_id = f"native-xauusd-15m:{signal.candle_timestamp}"
    alert = AlgoBarsAlert(
        symbol="XAUUSD",
        direction="long",
        price=signal.price,
        stop_loss=signal.stop_loss,
        take_profit=signal.take_profit,
        timeframe="15m",
        setup="native_20bar_ema50_breakout",
        event_id=event_id,
    )

    db = SessionLocal()
    try:
        result = process_algobars_alert(alert, db)
        logger.info(
            "Native XAUUSD breakout processed candle=%s status=%s",
            signal.candle_timestamp,
            result["status"],
        )
        return result
    except Exception:
        db.rollback()
        logger.exception(
            "Failed to process native XAUUSD breakout candle=%s",
            signal.candle_timestamp,
        )
        raise
    finally:
        db.close()
