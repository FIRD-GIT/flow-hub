"""Optional scheduled XAUUSD breakout scan; paper-trading only."""

import json
import logging

from app.database import SessionLocal
from app.models.activity_log import ActivityLog
from app.routers.algobars import AlgoBarsAlert, process_algobars_alert
from app.services.native_breakout_scanner import detect_latest_breakout
from app.services.trading_bot import get_ohlc

logger = logging.getLogger("flow.trading.native_breakout")


async def run_native_breakout_scan(trigger: str = "scheduled"):
    """Scan the newest closed XAUUSD 15m candle and submit any signal."""
    db = SessionLocal()
    try:
        frame = await get_ohlc("XAUUSD", "15m")
        signal = detect_latest_breakout(frame)
        if signal is None:
            result = {"accepted": False, "status": "no_signal"}
            candle_timestamp = None
            logger.info("Native XAUUSD breakout scan found no eligible closed-candle signal")
        else:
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
            result = process_algobars_alert(alert, db)
            candle_timestamp = signal.candle_timestamp

        result = {**result, "trigger": trigger, "candle_timestamp": candle_timestamp}
        db.add(
            ActivityLog(
                action="native_breakout_scan",
                details=json.dumps(
                    {
                        "trigger": trigger,
                        "status": result["status"],
                        "candle_timestamp": candle_timestamp,
                    }
                ),
                success=True,
            )
        )
        db.commit()
        logger.info(
            "Native XAUUSD breakout scan trigger=%s candle=%s status=%s",
            trigger,
            candle_timestamp,
            result["status"],
        )
        return result
    except Exception:
        db.rollback()
        try:
            db.add(
                ActivityLog(
                    action="native_breakout_scan",
                    details=json.dumps(
                        {"trigger": trigger, "status": "error"}
                    ),
                    success=False,
                )
            )
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Failed to persist native breakout scan error status")
        logger.exception("Native XAUUSD breakout scan failed trigger=%s", trigger)
        raise
    finally:
        db.close()
