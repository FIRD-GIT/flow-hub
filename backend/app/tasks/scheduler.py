"""
APScheduler Configuration
"""
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.config import settings

logger = logging.getLogger("flow.scheduler")
scheduler = AsyncIOScheduler()


def start_scheduler():
    if scheduler.running:
        logger.info("FLOW scheduler already running")
        return

    from app.tasks.trading_tasks import run_trading_analysis
    from app.tasks.macro_tasks import run_macro_update
    from app.tasks.job_tasks import run_job_scrapers
    from app.tasks.health_tasks import run_health_checks
    from app.tasks.paper_trade_tasks import run_paper_trade_updates

    scheduler.add_job(
        run_trading_analysis,
        trigger=IntervalTrigger(minutes=15),
        id="trading_analysis",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    if settings.ENABLE_NATIVE_BREAKOUT_SCANNER:
        from app.tasks.native_breakout_tasks import run_native_breakout_scan

        scheduler.add_job(
            run_native_breakout_scan,
            trigger=IntervalTrigger(minutes=15),
            id="native_xauusd_breakout",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
    scheduler.add_job(
        run_paper_trade_updates,
        trigger=IntervalTrigger(minutes=5),
        id="paper_trade_outcomes",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        run_macro_update,
        trigger=IntervalTrigger(hours=max(1, settings.MACRO_SCAN_INTERVAL_HOURS)),
        id="macro_evidence_update",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        run_job_scrapers,
        trigger=IntervalTrigger(hours=6),
        id="job_scrapers",
        replace_existing=True,
    )
    scheduler.add_job(
        run_health_checks,
        trigger=IntervalTrigger(minutes=1),
        id="health_checks",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("FLOW scheduler started")
    logger.info("Trading scan scheduled every 15 minutes")
    logger.info("Paper-trade outcomes scheduled every 5 minutes")
    logger.info(
        "Macro evidence and context scheduled every %s hour(s)",
        max(1, settings.MACRO_SCAN_INTERVAL_HOURS),
    )
    logger.info("Job scrapers scheduled every 6 hours")
    logger.info("Health checks scheduled every minute")


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("FLOW scheduler stopped")