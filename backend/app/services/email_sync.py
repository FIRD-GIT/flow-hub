"""Email Updates sync: read job-related emails, classify, match, suggest, and auto-update jobs.

Safety:
  - Only reads Gmail; never sends, deletes, or modifies labels.
  - With auto_update=False (default): only creates EmailUpdate suggestion records;
    the Job status change happens only via the explicit approve action.
  - With auto_update=True (used by Job Tracker scan): matched jobs are updated
    immediately and unmatched emails create new Job records from extracted details.
"""
import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.email_update import EmailUpdate
from app.models.job import Job
from app.services.email_classifier import classify_email, match_email_to_job
from app.services.gmail_client import GmailClient, GmailNotConfiguredError, is_configured

logger = logging.getLogger("flow.email_updates.sync")


def _existing_message_ids(db: Session) -> set:
    return set(row[0] for row in db.query(EmailUpdate.message_id).all())


def extract_job_details(
    subject: Optional[str],
    body_excerpt: Optional[str],
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Extract company, role, and date applied from email content."""
    haystack = f"{subject or ''} {body_excerpt or ''}"

    company = None
    role = None
    date_applied = None

    # Company extraction
    company_match = re.search(
        r"(?:at|from|by|company|inc|llc|ltd|corp|co\.)\s+([A-Z][a-zA-Z]+(?:\s+(?:Inc|LLC|Ltd|Corp|Co|Industries|Technologies|Solutions|Group|Holdings))?)",
        haystack,
    )
    if company_match:
        company = company_match.group(1).strip()

    # Role extraction
    role_match = re.search(
        r"(?:position|role|title|job)\s+(?:is|are|was|be)\s+([A-Z][a-zA-Z\s]+?)(?:\s+at|\s+in|\s+for|\s*\.\s*|$)",
        haystack,
    )
    if not role_match:
        role_match = re.search(
            r"(?:hiring|recruiting)\s+for\s+([A-Z][a-zA-Z\s]+?)(?:\s+at|\s+in|\s+for|\s*\.\s*|$)",
            haystack,
        )
    if not role_match:
        role_match = re.search(
            r"\b(senior?\s+(?:software|backend|frontend|full.?stack|devops|engineer|manager|director|analyst|consultant|specialist|designer|developer))\b",
            haystack,
            re.IGNORECASE,
        )
    if role_match:
        role = role_match.group(1).strip()

    # Date extraction
    date_match = re.search(r"(\d{4}[-/]\d{2}[-/]\d{2})", haystack)
    if date_match:
        date_applied = date_match.group(1)

    return company, role, date_applied


async def sync_email_updates(
    db: Session,
    *,
    max_messages: int = 50,
    auto_update: bool = False,
    gmail_client: Optional[GmailClient] = None,
) -> Dict[str, Any]:
    """Read job-related emails and create reviewable suggestions."""
    if not is_configured() and gmail_client is None:
        return {
            "checked": 0,
            "suggestions_created": 0,
            "jobs_created": 0,
            "jobs_updated": 0,
            "message": "Gmail is not configured. Set GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET and GMAIL_REFRESH_TOKEN in .env.",
        }

    client = gmail_client or GmailClient()
    owned_client = gmail_client is None

    try:
        try:
            messages = await client.fetch_job_related_messages(max_messages=max_messages)
        except GmailNotConfiguredError as exc:
            return {"checked": 0, "suggestions_created": 0, "jobs_created": 0, "jobs_updated": 0, "message": str(exc)}
    finally:
        if owned_client:
            await client.aclose()

    existing = _existing_message_ids(db)
    jobs = db.query(Job).all()

    suggestions_created = 0
    jobs_created = 0
    jobs_updated = 0

    for msg in messages:
        mid = msg["message_id"]
        if mid in existing:
            continue

        category, proposed = classify_email(msg.get("subject"), msg.get("body_excerpt"))
        job_id, confidence, rationale = match_email_to_job(
            sender=msg.get("sender"),
            subject=msg.get("subject"),
            body_excerpt=msg.get("body_excerpt"),
            jobs=jobs,
        )

        if auto_update and job_id is not None:
            job = db.query(Job).filter(Job.id == job_id).first()
            if job is not None and proposed is not None:
                job.status = proposed
                job.notes = rationale
                job.updated_at = datetime.now()
                jobs_updated += 1
                db.commit()

        elif auto_update and job_id is None:
            company, role, date_applied_str = extract_job_details(
                msg.get("subject"), msg.get("body_excerpt")
            )
            if company and role:
                new_job = Job(
                    company=company,
                    role=role,
                    date_applied=datetime.now(),
                    status=proposed if proposed else "saved",
                    source="email",
                    notes=rationale or f"Detected category: {category}",
                    url=None,
                    job_url=None,
                )
                db.add(new_job)
                db.commit()
                db.refresh(new_job)
                job_id = new_job.id
                jobs_created += 1
                jobs = db.query(Job).all()

        update = EmailUpdate(
            job_id=job_id,
            message_id=mid,
            thread_id=msg.get("thread_id"),
            sender=msg.get("sender"),
            subject=msg.get("subject"),
            received_at=msg.get("received_at"),
            detected_category=category,
            proposed_status=proposed if job_id else None,
            confidence=f"{confidence:.2f}" if job_id else None,
            rationale=rationale if job_id else None,
            review_status="pending" if job_id else "unmatched",
            body_excerpt=msg.get("body_excerpt"),
        )
        db.add(update)
        existing.add(mid)
        suggestions_created += 1

    db.commit()

    message = f"Scanned {len(messages)} emails; created {suggestions_created} new suggestion(s)."
    if auto_update:
        message += f" Updated {jobs_updated} job(s) and created {jobs_created} new job(s)."
    if not is_configured():
        message += " (Gmail not configured - showing fixture results.)"

    logger.info(
        "Email sync :: checked=%d created=%d jobs_created=%d jobs_updated=%d",
        len(messages), suggestions_created, jobs_created, jobs_updated,
    )
    return {
        "checked": len(messages),
        "suggestions_created": suggestions_created,
        "jobs_created": jobs_created,
        "jobs_updated": jobs_updated,
        "message": message,
    }
