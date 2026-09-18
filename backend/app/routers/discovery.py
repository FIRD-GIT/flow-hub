"""Job Discovery Inbox router.

Exposes the review inbox for harvested job postings. No application records
are created and no applications are automated: conversion to a tracked Job
is always an explicit, user-initiated action.
"""
import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.job import Job
from app.models.opportunity import Opportunity, OPPORTUNITY_STATUSES
from app.schemas.opportunity import (
    OpportunityConvertedOut,
    OpportunityOut,
    OpportunityStatusUpdate,
    RefreshCounters,
    SourcesStatus,
)
from app.services.discovery_refresh import refresh_from_configured_sources
from app.services.discovery_sources import discovery_sources_status

logger = logging.getLogger("flow.discovery.api")

router = APIRouter()


@router.get("/opportunities", response_model=list[OpportunityOut])
async def list_opportunities(
    status: Optional[str] = Query(None, description="Filter by status"),
    db: Session = Depends(get_db),
):
    query = db.query(Opportunity)
    if status:
        query = query.filter(Opportunity.status == status)
    return query.order_by(Opportunity.discovered_at.desc(), Opportunity.id.desc()).all()


@router.get("/opportunities/{opportunity_id}", response_model=OpportunityOut)
async def get_opportunity(opportunity_id: int, db: Session = Depends(get_db)):
    opp = db.query(Opportunity).filter(Opportunity.id == opportunity_id).first()
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    return opp


@router.patch("/opportunities/{opportunity_id}", response_model=OpportunityOut)
async def update_opportunity_status(
    opportunity_id: int,
    body: OpportunityStatusUpdate,
    db: Session = Depends(get_db),
):
    opp = db.query(Opportunity).filter(Opportunity.id == opportunity_id).first()
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    if body.status not in OPPORTUNITY_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"status must be one of: {', '.join(OPPORTUNITY_STATUSES)}",
        )
    opp.status = body.status
    db.commit()
    db.refresh(opp)
    return opp


@router.post("/opportunities/{opportunity_id}/convert", response_model=OpportunityConvertedOut)
async def convert_opportunity(
    opportunity_id: int,
    db: Session = Depends(get_db),
):
    """Explicitly convert a discovery into a tracked application.

    Only reliable fields are prefilled; the original URL is retained; the
    discovery record is marked converted. This never happens automatically.
    """
    opp = db.query(Opportunity).filter(Opportunity.id == opportunity_id).first()
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    if opp.status == "converted":
        raise HTTPException(status_code=409, detail="Opportunity already converted")

    job = Job(
        company=opp.company,
        role=opp.title,
        url=opp.url,
        source=f"discovery:{opp.source}",
        status="saved",
        location=opp.location,
        notes=opp.match_reason,
    )
    db.add(job)
    db.flush()

    opp.status = "converted"
    db.commit()
    db.refresh(opp)
    db.refresh(job)

    logger.info("Converted opportunity %d -> job %d (%s / %s)", opp.id, job.id, opp.company, opp.title)

    return OpportunityConvertedOut(
        id=opp.id,
        company=opp.company,
        role=opp.title,
        url=opp.url,
        source=opp.source,
        location=opp.location,
        status=opp.status,
        job_id=job.id,
    )


@router.post("/refresh", response_model=RefreshCounters)
async def refresh_opportunities(db: Session = Depends(get_db)):
    """Manually trigger a refresh from all configured (allowlisted) sources."""
    counters = await refresh_from_configured_sources(db)
    return RefreshCounters(**counters)


@router.get("/sources", response_model=SourcesStatus)
async def list_sources():
    """Report which discovery sources are configured (no secrets exposed)."""
    return SourcesStatus(**discovery_sources_status())
