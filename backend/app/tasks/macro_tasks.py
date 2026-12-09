import logging

from app.database import SessionLocal
from app.services.macro_analysis import generate_macro_briefs
from app.services.macro_sources import update_macro_sources

logger = logging.getLogger("flow.macro.task")


async def run_macro_update() -> None:
    db = SessionLocal()
    try:
        counts = await update_macro_sources(db)
        brief_count = await generate_macro_briefs(db)
        logger.info(
            "Macro update completed sources=%s briefs=%s",
            counts,
            brief_count,
        )
    except Exception:
        db.rollback()
        logger.exception("Macro evidence update aborted")
    finally:
        db.close()
