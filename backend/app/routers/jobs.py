from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database import get_db
from app.models.job import Job
from app.models.job_activity import JobActivity
from app.schemas.job import JOB_STATUSES, JobCreate, JobUpdate, JobResponse
from app.utils.clock import naive_utcnow

router = APIRouter()


@router.get("", response_model=List[JobResponse])
@router.get("/", response_model=List[JobResponse], include_in_schema=False)
async def list_jobs(
    status: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    company: Optional[str] = Query(None),
    search: Optional[str] = Query(None, description="Search in company and role"),
    db: Session = Depends(get_db),
):
    query = db.query(Job)
    if status:
        query = query.filter(Job.status == status)
    if source:
        query = query.filter(Job.source == source)
    if company:
        query = query.filter(Job.company.ilike(f"%{company}%"))
    if search:
        query = query.filter(
            or_(
                Job.company.ilike(f"%{search}%"),
                Job.role.ilike(f"%{search}%"),
            )
        )
    return query.order_by(Job.date_applied.desc().nullslast(), Job.created_at.desc()).all()


@router.post("", response_model=JobResponse)
@router.post("/", response_model=JobResponse, include_in_schema=False)
async def create_job(job: JobCreate, db: Session = Depends(get_db)):
    values = job.model_dump()
    if values.get("job_url") and not values.get("url"):
        values["url"] = values["job_url"]
    values.pop("job_url", None)
    db_job = Job(**values)
    db.add(db_job)
    # Job row and its "created" audit entry must land in one transaction so a
    # failure can never leave a tracked application without its audit trail.
    db.flush()
    db.add(JobActivity(job_id=db_job.id, action="created", details="Application added to the tracker."))
    db.commit()
    db.refresh(db_job)
    return db_job


@router.get("/latest")
async def latest_jobs(limit: int = 10, db: Session = Depends(get_db)):
    """Latest jobs for dashboard rendering - DB only, never calls the LLM."""
    jobs = db.query(Job).order_by(Job.date_applied.desc().nullslast(), Job.created_at.desc()).limit(limit).all()
    return [
        {
            "id": j.id,
            "company": j.company,
            "role": j.role,
            "status": j.status,
            "source": j.source,
            "location": j.location,
            "job_url": j.job_url or j.url,
            "date_applied": j.date_applied.isoformat() if j.date_applied else None,
        }
        for j in jobs
    ]


@router.get("/summary")
async def job_summary(db: Session = Depends(get_db)):
    now = naive_utcnow()
    counts = {
        status: db.query(func.count(Job.id)).filter(Job.status == status).scalar() or 0
        for status in JOB_STATUSES
    }
    active_statuses = ["applied", "assessment", "interview", "offer"]
    upcoming_followups = (
        db.query(func.count(Job.id))
        .filter(Job.next_action_at.isnot(None), Job.next_action_at >= now)
        .scalar()
        or 0
    )
    week_start = now - timedelta(days=now.weekday())
    applied_this_week = (
        db.query(func.count(Job.id))
        .filter(Job.date_applied.isnot(None), Job.date_applied >= week_start)
        .scalar()
        or 0
    )
    excluded = ["rejected", "withdrawn"]
    overdue_actions = (
        db.query(func.count(Job.id))
        .filter(
            ~Job.status.in_(excluded),
            Job.next_action_at.isnot(None),
            Job.next_action_at < now,
        )
        .scalar()
        or 0
    )
    deadlines_within_7_days = (
        db.query(func.count(Job.id))
        .filter(
            ~Job.status.in_(excluded),
            Job.deadline.isnot(None),
            Job.deadline >= now,
            Job.deadline <= now + timedelta(days=7),
        )
        .scalar()
        or 0
    )
    return {
        "total": sum(counts.values()),
        "counts_by_status": counts,
        "active": sum(counts[status] for status in active_statuses),
        "upcoming_followups": upcoming_followups,
        "applied_this_week": applied_this_week,
        "interviews": counts["interview"],
        "offers": counts["offer"],
        "overdue_actions": overdue_actions,
        "deadlines_within_7_days": deadlines_within_7_days,
    }


@router.get("/follow-ups")
async def job_follow_ups(db: Session = Depends(get_db)):
    """Return prioritized, read-only application follow-up items."""
    now = naive_utcnow()
    seven_days = now + timedelta(days=7)
    stale_cutoff = now - timedelta(days=7)
    excluded = ["rejected", "withdrawn"]
    jobs = (
        db.query(Job)
        .filter(~Job.status.in_(excluded))
        .order_by(Job.next_action_at.asc().nullslast(), Job.deadline.asc().nullslast())
        .all()
    )
    priority = {
        "overdue_follow_up": 0,
        "upcoming_follow_up": 1,
        "upcoming_deadline": 2,
        "stale_application": 3,
    }
    items = []
    for job in jobs:
        attention_type = None
        attention_at = None
        if job.next_action_at and job.next_action_at < now:
            attention_type, attention_at = "overdue_follow_up", job.next_action_at
        elif job.next_action_at and job.next_action_at <= seven_days:
            attention_type, attention_at = "upcoming_follow_up", job.next_action_at
        elif job.deadline and now <= job.deadline <= seven_days:
            attention_type, attention_at = "upcoming_deadline", job.deadline
        elif (
            job.status in ["applied", "assessment", "interview"]
            and job.date_applied
            and job.date_applied <= stale_cutoff
            and not job.next_action_at
        ):
            attention_type, attention_at = "stale_application", job.date_applied
        if attention_type:
            items.append({
                "id": job.id,
                "company": job.company,
                "role": job.role,
                "status": job.status,
                "next_action_at": job.next_action_at,
                "deadline": job.deadline,
                "date_applied": job.date_applied,
                "attention_type": attention_type,
                "attention_at": attention_at,
                "notes": job.notes[:160] if job.notes else None,
                "_sort": (priority[attention_type], attention_at or now),
            })
    items.sort(key=lambda item: item["_sort"])
    for item in items:
        item.pop("_sort", None)
    return {"total_count": len(items), "items": items}


@router.get("/{job_id}/activity")
async def job_activity(
    job_id: int,
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Return local application history newest-first."""
    if not db.query(Job).filter(Job.id == job_id).first():
        raise HTTPException(status_code=404, detail="Job not found")
    activities = (
        db.query(JobActivity)
        .filter(JobActivity.job_id == job_id)
        .order_by(JobActivity.timestamp.desc(), JobActivity.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": item.id,
            "action": item.action,
            "details": item.details,
            "timestamp": item.timestamp,
            "success": item.success,
        }
        for item in activities
    ]


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.put("/{job_id}")
async def update_job(job_id: int, job_update: JobUpdate, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    values = job_update.model_dump(exclude_unset=True)
    if values.get("job_url") and not values.get("url"):
        values["url"] = values["job_url"]
    values.pop("job_url", None)
    changed = []
    old_status = job.status
    for key, value in values.items():
        if getattr(job, key) != value:
            changed.append((key, getattr(job, key), value))
        setattr(job, key, value)
    # Job mutation and its audit entries share one transaction so the two can
    # never diverge (no committed status change without its activity record).
    for key, old_value, new_value in changed:
        if key == "status":
            details = f"Status changed from {str(old_value).capitalize()} to {str(new_value).capitalize()}."
            action = "status_changed"
        elif key == "notes":
            details = "Application notes changed."
            action = "notes_changed"
        elif key in {"deadline", "next_action_at"}:
            details = f"{key.replace('_', ' ').capitalize()} changed."
            action = f"{key}_changed"
        else:
            details = f"Application field changed: {key.replace('_', ' ')}."
            action = "updated"
        db.add(JobActivity(job_id=job.id, action=action, details=details))
    db.commit()
    db.refresh(job)
    return job


@router.patch("/{job_id}", response_model=JobResponse)
async def patch_job(job_id: int, job_update: JobUpdate, db: Session = Depends(get_db)):
    return await update_job(job_id, job_update, db)


@router.delete("/{job_id}")
async def delete_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    db.add(JobActivity(job_id=job.id, action="deleted", details="Application removed from the tracker."))
    db.flush()
    db.delete(job)
    db.commit()
    return {"message": "Job deleted"}

@router.post("/scan-emails")
async def scan_emails(
    db: Session = Depends(get_db),
    max_messages: int = 50,
):
    """Scan inbox for job-related emails and auto-update/create job records."""
    from app.services.email_sync import sync_email_updates

    result = await sync_email_updates(
        db,
        max_messages=max_messages,
        auto_update=True,
    )
    return result
