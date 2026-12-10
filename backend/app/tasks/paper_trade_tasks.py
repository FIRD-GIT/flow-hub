"""Scheduled evaluation of simulated paper positions."""
import logging

from app.database import SessionLocal
from app.services.paper_trade_manager import update_open_paper_trades

logger = logging.getLogger("flow.trading.paper.task")


async def run_paper_trade_updates():
    db = SessionLocal()
    try:
        result = await update_open_paper_trades(db)
        if result["open_checked"]:
            logger.info(
                "paper_trade_update_complete open_checked=%d closed=%d",
                result["open_checked"],
                result["closed"],
            )
    finally:
        db.close()
