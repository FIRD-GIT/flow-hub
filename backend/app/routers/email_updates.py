"""Email Updates Inbox router.

Exposes reviewable status-change suggestions mined from Gmail. No email is
sent, no Gmail label is modified, and no Job status is changed automatically.
The approve action is the only path that mutates a tracked application.
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.email_update import EmailUpdate, EMAIL_REVIEW_STATUSES
from app.models.job import Job
from app.models.job_activity import JobActivity
from app.schemas.email_update import (
    EmailSyncResult,
    EmailUpdateOut,
    EmailUpdateReview,
    GmailSetupStatus,
)
from app.services.email_sync import sync_email_updates
from app.services.gmail_client import setup_status

logger = logging.getLogger("flow.email_updates.api")

router = APIRouter()


@router.get("/updates", response_model=list[EmailUpdateOut])
async def list_updates(
    review_status: Optional[str] = Query(None, description="Filter by review status"),
    db: Session = Depends(get_db),
):
    query = db.query(EmailUpdate)
    if review_status:
        query = query.filter(EmailUpdate.review_status == review_status)
    return query.order_by(EmailUpdate.discovered_at.desc(), EmailUpdate.id.desc()).all()


@router.get("/updates/{update_id}", response_model=EmailUpdateOut)
async def get_update(update_id: int, db: Session = Depends(get_db)):
    item = db.query(EmailUpdate).filter(EmailUpdate.id == update_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Email update not found")
    return item


@router.post("/updates/{update_id}/review", response_model=EmailUpdateOut)
async def review_update(
    update_id: int,
    body: EmailUpdateReview,
    db: Session = Depends(get_db),
):
    """Approve or dismiss a status suggestion.

    Approve: updates the linked Job status and writes a JobActivity entry.
    Dismiss: simply marks the suggestion reviewed. No Job is mutated.
    """
    item = db.query(EmailUpdate).filter(EmailUpdate.id == update_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Email update not found")
    if body.review_status not in EMAIL_REVIEW_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"review_status must be one of: {', '.join(EMAIL_REVIEW_STATUSES)}",
        )
    if item.review_status != "pending" and body.review_status == "approved":
        raise HTTPException(status_code=409, detail="Suggestion already reviewed")

    item.review_status = body.review_status

    if body.review_status == "approved":
        if item.job_id is None:
            raise HTTPException(status_code=409, detail="Cannot approve an unmatched suggestion without a job_id")
        if item.proposed_status is None:
            raise HTTPException(status_code=409, detail="No proposed status to apply")
        job = db.query(Job).filter(Job.id == item.job_id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Linked job no longer exists")
        old_status = job.status
        job.status = item.proposed_status
        db.add(JobActivity(
            job_id=job.id,
            action="status_changed",
            details=f"Status changed from {str(old_status).capitalize()} to {str(item.proposed_status).capitalize()} (via email update #{item.id}).",
        ))
        logger.info("Approved email update #%d: job %d status %s -> %s", item.id, job.id, old_status, item.proposed_status)
    else:
        logger.info("Dismissed email update #%d", item.id)

    db.commit()
    db.refresh(item)
    return item


@router.get("/setup", response_model=GmailSetupStatus)
async def gmail_setup_status():
    """Report whether Gmail integration is configured (no secrets exposed)."""
    return GmailSetupStatus(**setup_status())


@router.post("/sync", response_model=EmailSyncResult)
async def trigger_email_sync(
    max_messages: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Manually trigger a read-only sync of job-related emails."""
    result = await sync_email_updates(db, max_messages=max_messages)
    return EmailSyncResult(**result)
