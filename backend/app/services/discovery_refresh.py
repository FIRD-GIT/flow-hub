"""Discovery refresh: import matched postings from permitted sources.

Guarantees:
  - only allowlisted sources are fetched (no arbitrary URLs),
  - dedupe on (source, external_id) via DB unique constraint + in-batch set,
  - only title-matched postings are stored, each with a match_reason,
  - never creates Job records; never mutates existing applications.
"""
import logging
from typing import Dict, List, Tuple

from sqlalchemy.orm import Session

from app.models.opportunity import Opportunity
from app.services.discovery_matcher import match_opportunity
from app.services.discovery_sources import configured_greenhouse_boards
from app.services.greenhouse import GreenhouseClient

logger = logging.getLogger("flow.discovery")


def _existing_keys(db: Session) -> set:
    return set(db.query(Opportunity.source, Opportunity.external_id).all())


def import_opportunities(db: Session, parsed_jobs: List[Dict]) -> Dict[str, int]:
    """Insert new matching opportunities. Returns counters for reporting."""
    existing = _existing_keys(db)
    seen_in_batch: set = set()
    inserted = skipped_existing = skipped_no_match = malformed = 0

    for job in parsed_jobs:
        key = (job.get("source") or "", str(job.get("external_id") or ""))
        if not key[1]:
            malformed += 1
            continue
        if key in existing or key in seen_in_batch:
            skipped_existing += 1
            continue

        is_match, reason = match_opportunity(
            title=job.get("title") or "",
            location=job.get("location") or "",
            description=job.get("raw_description") or "",
        )
        if not is_match:
            skipped_no_match += 1
            continue

        db.add(Opportunity(
            company=job.get("company") or "Unknown",
            title=job["title"],
            url=job.get("url"),
            source=key[0],
            external_id=key[1],
            location=job.get("location"),
            department=job.get("department"),
            posted_at=job.get("posted_at"),
            match_reason=reason,
            raw_description=job.get("raw_description"),
            status="new",
        ))
        seen_in_batch.add(key)
        inserted += 1

    db.commit()
    counters = {
        "fetched": len(parsed_jobs),
        "inserted": inserted,
        "skipped_existing": skipped_existing,
        "skipped_no_match": skipped_no_match,
        "malformed": malformed,
    }
    logger.info("Discovery refresh summary :: %s", counters)
    return counters


async def refresh_from_configured_sources(db: Session) -> Dict[str, int]:
    """Fetch from all configured (allowlisted) boards, then import matches."""
    boards = configured_greenhouse_boards()
    if not boards:
        logger.warning("No discovery sources configured; nothing to refresh.")
        return {"fetched": 0, "inserted": 0, "skipped_existing": 0,
                "skipped_no_match": 0, "malformed": 0, "boards": 0}

    client = GreenhouseClient()
    try:
        parsed = await client.fetch_boards(boards)
    finally:
        await client.aclose()

    counters = import_opportunities(db, parsed)
    counters["boards"] = len(boards)
    return counters
