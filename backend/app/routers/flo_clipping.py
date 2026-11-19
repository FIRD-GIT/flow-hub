"""
FLO Clipping Router
FLO orchestration endpoints for the clipping pipeline.

All endpoints are mounted under /api/flo/clipping.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List

from app.database import get_db
from app.models.task import Task
from app.models.analysis_job import AnalysisJob
from app.models.clip_candidate import ClipCandidate
from app.models.render_output import RenderOutput
from app.services.clipping_orchestrator import get_orchestrator, CLIPPING_STAGES

router = APIRouter()


# ── Request / Response Schemas ──────────────────────────────────────────────

class ClippingJobCreate(BaseModel):
    source_path: str = Field(..., min_length=1, max_length=2000)
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    priority: int = 0
    rights_status: str = Field("unknown", pattern="^(unknown|owned|licensed|authorized|blocked)$")
    rights_holder: Optional[str] = None
    permission_reference: Optional[str] = None
    source_type: str = Field("recorded", pattern="^(recorded|live)$")
    source_url: Optional[str] = None
    mime_type: Optional[str] = None
    duration_ms: Optional[int] = Field(None, gt=0)


class ClippingRetryRequest(BaseModel):
    task_id: int = Field(..., gt=0)


class ClippingCancelRequest(BaseModel):
    reason: Optional[str] = None


class ClippingApprovalRequest(BaseModel):
    approved: bool
    approved_by: Optional[int] = None


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post("/submit")
def submit_clipping_job(req: ClippingJobCreate, db: Session = Depends(get_db)):
    """
    Submit a new clipping job to FLO.
    Creates parent task, media asset, and starts the pipeline.
    """
    orchestrator = get_orchestrator(db)
    payload = {
        "rights_status": req.rights_status,
        "rights_holder": req.rights_holder,
        "permission_reference": req.permission_reference,
        "source_type": req.source_type,
        "source_url": req.source_url,
        "mime_type": req.mime_type,
        "duration_ms": req.duration_ms,
    }
    result = orchestrator.submit_clipping_job(
        source_path=req.source_path,
        title=req.title,
        description=req.description,
        priority=req.priority,
        payload=payload,
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Submission failed"))
    return result


@router.get("/jobs")
def list_clipping_jobs(
    status: Optional[str] = Query(None, description="Filter by task status"),
    department: Optional[str] = Query("clipping", description="Filter by department"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """List all clipping jobs with optional filtering."""
    q = db.query(Task).filter(Task.department == department)
    if status:
        q = q.filter(Task.status == status)
    total = q.count()
    tasks = q.order_by(Task.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "jobs": [
            {
                "id": t.id,
                "title": t.title,
                "description": t.description,
                "status": t.status,
                "priority": t.priority,
                "clipping_stage": t.clipping_stage,
                "clipping_asset_id": t.clipping_asset_id,
                "clipping_job_id": t.clipping_job_id,
                "clipping_render_id": t.clipping_render_id,
                "clipping_candidate_id": t.clipping_candidate_id,
                "retry_count": t.retry_count,
                "max_retries": t.max_retries,
                "next_retry_at": t.next_retry_at,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "updated_at": t.updated_at.isoformat() if t.updated_at else None,
            }
            for t in tasks
        ],
    }


@router.get("/jobs/{task_id}")
def get_clipping_job_status(task_id: int, db: Session = Depends(get_db)):
    """
    Get full status of a clipping job:
    parent task + subtasks + analysis jobs + render outputs.
    """
    orchestrator = get_orchestrator(db)
    result = orchestrator.get_job_status(task_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("error", "Job not found"))
    return result


@router.get("/jobs/{task_id}/subtasks")
def get_job_subtasks(task_id: int, db: Session = Depends(get_db)):
    """Get all subtasks of a clipping job."""
    parent = db.query(Task).filter(Task.id == task_id).first()
    if not parent:
        raise HTTPException(status_code=404, detail="Job not found")

    subtasks = db.query(Task).filter(Task.parent_id == task_id).order_by(Task.created_at.asc()).all()
    return [
        {
            "id": st.id,
            "title": st.title,
            "status": st.status,
            "clipping_stage": st.clipping_stage,
            "assigned_agent_id": st.assigned_agent_id,
            "payload": st.payload,
            "result": st.result,
            "error_message": st.error_message,
            "retry_count": st.retry_count,
            "created_at": st.created_at.isoformat() if st.created_at else None,
        }
        for st in subtasks
    ]


@router.get("/jobs/{task_id}/candidates")
def get_job_candidates(task_id: int, db: Session = Depends(get_db)):
    """Get all clip candidates associated with a job."""
    parent = db.query(Task).filter(Task.id == task_id).first()
    if not parent:
        raise HTTPException(status_code=404, detail="Job not found")

    asset_id = parent.clipping_asset_id
    candidates = []
    if asset_id:
        candidates = db.query(ClipCandidate).filter(
            ClipCandidate.asset_id == asset_id
        ).order_by(ClipCandidate.score.desc()).all()

    return [
        {
            "id": c.id,
            "asset_id": c.asset_id,
            "start_ms": c.start_ms,
            "end_ms": c.end_ms,
            "title": c.title,
            "reason": c.reason,
            "confidence": c.confidence,
            "score": c.score,
            "state": c.state,
            "context_explanation": c.context_explanation,
            "boundary_rationale": c.boundary_rationale,
            "uncertainty": c.uncertainty,
        }
        for c in candidates
    ]


@router.get("/jobs/{task_id}/renders")
def get_job_render_outputs(task_id: int, db: Session = Depends(get_db)):
    """Get all render outputs associated with a job."""
    parent = db.query(Task).filter(Task.id == task_id).first()
    if not parent:
        raise HTTPException(status_code=404, detail="Job not found")

    render_outputs = []
    asset_id = parent.clipping_asset_id
    if asset_id:
        candidates = db.query(ClipCandidate).filter(ClipCandidate.asset_id == asset_id).all()
        for cand in candidates:
            renders = db.query(RenderOutput).filter(RenderOutput.candidate_id == cand.id).all()
            render_outputs.extend(renders)

    return [
        {
            "id": r.id,
            "candidate_id": r.candidate_id,
            "style": r.style,
            "output_path": r.output_path,
            "status": r.status,
            "width": r.width,
            "height": r.height,
            "duration_ms": r.duration_ms,
            "audio_present": r.audio_present,
            "qa_status": r.qa_status,
            "qa_score": r.qa_score,
            "approved": r.approved,
            "approved_by": r.approved_by,
            "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in render_outputs
    ]


@router.post("/jobs/{task_id}/approve/{render_id}")
def approve_render_output(
    task_id: int,
    render_id: int,
    req: ClippingApprovalRequest,
    db: Session = Depends(get_db),
):
    """Approve a render output for publication."""
    render = db.query(RenderOutput).filter(RenderOutput.id == render_id).first()
    if not render:
        raise HTTPException(status_code=404, detail="Render output not found")

    render.approved = req.approved
    render.approved_by = req.approved_by
    from app.utils.clock import naive_utcnow
    render.approved_at = naive_utcnow()
    db.commit()
    db.refresh(render)

    return {
        "success": True,
        "render_id": render.id,
        "approved": render.approved,
        "approved_by": render.approved_by,
        "approved_at": render.approved_at.isoformat() if render.approved_at else None,
    }


@router.post("/jobs/{task_id}/cancel")
def cancel_clipping_job(task_id: int, req: ClippingCancelRequest, db: Session = Depends(get_db)):
    """Cancel a clipping job and all its subtasks."""
    orchestrator = get_orchestrator(db)
    result = orchestrator.cancel_job(task_id, req.reason)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Cancellation failed"))
    return result


@router.post("/jobs/{task_id}/retry")
def retry_clipping_job(task_id: int, db: Session = Depends(get_db)):
    """Retry a failed clipping job."""
    orchestrator = get_orchestrator(db)
    result = orchestrator.retry_job(task_id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Retry failed"))
    return result


@router.get("/stages")
def list_pipeline_stages():
    """List all pipeline stages in the clipping orchestration."""
    return [
        {
            "name": stage[0],
            "job_kind": stage[1],
            "description": stage[2],
            "index": idx,
        }
        for idx, stage in enumerate(CLIPPING_STAGES)
    ]


@router.get("/capabilities")
def get_clipping_capabilities(db: Session = Depends(get_db)):
    """Return current clipping capabilities and status."""
    total_jobs = db.query(Task).filter(Task.department == "clipping").count()
    completed = db.query(Task).filter(
        Task.department == "clipping",
        Task.status == "completed",
    ).count()
    in_progress = db.query(Task).filter(
        Task.department == "clipping",
        Task.status.in_(["pending", "in_progress"]),
    ).count()
    failed = db.query(Task).filter(
        Task.department == "clipping",
        Task.status == "failed",
    ).count()

    total_renders = db.query(RenderOutput).count()
    approved_renders = db.query(RenderOutput).filter(RenderOutput.approved.is_(True)).count()

    return {
        "total_jobs": total_jobs,
        "completed_jobs": completed,
        "in_progress_jobs": in_progress,
        "failed_jobs": failed,
        "total_renders": total_renders,
        "approved_renders": approved_renders,
        "pipeline_stages": [stage[0] for stage in CLIPPING_STAGES],
    }