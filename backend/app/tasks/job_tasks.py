"""
Job Scraper Tasks - runs every 6 hours

Note: this legacy scraper reports counts only. Discovered postings are NOT
auto-inserted as tracked applications; the Discovery Inbox
(POST /api/discovery/refresh, explicit /convert) is the user-reviewed path.
"""
import logging

from app.services.job_scraper import fetch_all_jobs

logger = logging.getLogger("flow.jobs.tasks")


async def run_job_scrapers():
    jobs = await fetch_all_jobs()
    logger.info("Scheduled job scraper fetched %d postings (report-only)", len(jobs))