"""
APScheduler Configuration
"""
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger("flow.scheduler")
scheduler = AsyncIOScheduler()


def start_scheduler():
    if scheduler.running:
        logger.info("FLOW scheduler already running")
        return

    from app.tasks.trading_tasks import run_trading_analysis
    from app.tasks.job_tasks import run_job_scrapers
    from app.tasks.health_tasks import run_health_checks

    scheduler.add_job(
        run_trading_analysis,
        trigger=IntervalTrigger(minutes=15),
        id="trading_analysis",
        replace_existing=True,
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
    logger.info("Job scrapers scheduled every 6 hours")
    logger.info("Health checks scheduled every minute")


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("FLOW scheduler stopped")