from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.analysis_job import AnalysisJob
from app.models.media_asset import MediaAsset
from app.schemas.analysis import AnalysisJobCreate, AnalysisJobResponse
from app.services.clipping_analysis import (
    run_fixture_candidate_generation,
    run_live_stream_capture,
    run_local_vod_processing,
    run_visual_analysis,
    run_event_detection,
    run_evidence_fusion,
    run_render_candidate,
)
from app.services.candidate_intelligence import run_candidate_intelligence
from app.services.live_capture import capture_live_source
from app.config import settings
from pathlib import Path

router = APIRouter()


@router.post("/jobs", response_model=AnalysisJobResponse)
def create_analysis_job(job: AnalysisJobCreate, db: Session = Depends(get_db)):
    if db.get(MediaAsset, job.asset_id) is None:
        raise HTTPException(status_code=404, detail="Media asset not found")
    existing = db.query(AnalysisJob).filter(
        AnalysisJob.idempotency_key == job.idempotency_key
    ).first()
    if existing:
        return existing
    record = AnalysisJob(**job.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/jobs", response_model=List[AnalysisJobResponse])
def list_analysis_jobs(db: Session = Depends(get_db)):
    return db.query(AnalysisJob).order_by(AnalysisJob.created_at.desc(), AnalysisJob.id.desc()).all()


@router.post("/jobs/{job_id}/run", response_model=AnalysisJobResponse)
def run_analysis_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(AnalysisJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Analysis job not found")
    if job.status == "completed":
        return job
    if job.kind == "fixture_candidate_generation":
        run_fixture_candidate_generation(job, db)
    elif job.kind == "local_vod_processing":
        try:
            run_local_vod_processing(job, db)
        except Exception as exc:
            db.rollback()
            job = db.get(AnalysisJob, job_id)
            job.attempts = (job.attempts or 0) + 1
            job.status = "failed"
            job.checkpoint = "failed"
            job.error_message = str(exc)
            db.commit()
    elif job.kind == "visual_analysis":
        try:
            run_visual_analysis(job, db)
        except Exception as exc:
            db.rollback()
            job = db.get(AnalysisJob, job_id)
            job.attempts = (job.attempts or 0) + 1
            job.status = "failed"
            job.checkpoint = "failed"
            job.error_message = str(exc)
            db.commit()
    elif job.kind == "event_detection":
        try:
            run_event_detection(job, db)
        except Exception as exc:
            db.rollback()
            job = db.get(AnalysisJob, job_id)
            job.attempts = (job.attempts or 0) + 1
            job.status = "failed"
            job.checkpoint = "failed"
            job.error_message = str(exc)
            db.commit()
    elif job.kind == "evidence_fusion":
        try:
            run_evidence_fusion(job, db)
        except Exception as exc:
            db.rollback()
            job = db.get(AnalysisJob, job_id)
            job.attempts = (job.attempts or 0) + 1
            job.status = "failed"
            job.checkpoint = "failed"
            job.error_message = str(exc)
            db.commit()
    elif job.kind == "candidate_intelligence":
        try:
            job.status = "running"
            job.attempts += 1
            job.checkpoint = "comparing_candidates"
            db.flush()
            count = run_candidate_intelligence(db)
            job.status = "completed"
            job.checkpoint = f"completed:{count}_relations"
            db.commit()
        except Exception as exc:
            db.rollback()
            job = db.get(AnalysisJob, job_id)
            job.attempts = (job.attempts or 0) + 1
            job.status = "failed"
            job.checkpoint = "failed"
            job.error_message = str(exc)
            db.commit()
    elif job.kind == "live_stream_capture":
        try:
            asset = db.get(MediaAsset, job.asset_id)
            if asset is None:
                raise ValueError("Live source asset not found")
            if not settings.CLIPPING_LIVE_STREAM_ENABLED:
                job.status = "blocked"
                job.checkpoint = "live_capture_disabled"
                job.error_message = "Live-stream capture is disabled until separately enabled and authorized"
                db.commit()
            else:
                if not asset.source_url:
                    raise ValueError("Live source URL is required")
                if asset.rights_status not in {"owned", "licensed", "authorized"}:
                    raise ValueError("Live source rights status does not authorize capture")
                job.status = "running"
                job.attempts += 1
                job.checkpoint = "capturing_live"
                db.flush()
                output_dir = Path(settings.CLIPPING_OUTPUT_DIR)
                output_dir.mkdir(parents=True, exist_ok=True)
                result = capture_live_source(
                    asset.source_url,
                    str(output_dir / f"live-{asset.id}-{job.id}.mp4"),
                )
                asset.source_path = result["output_path"]
                asset.status = "captured"
                job.status = "completed"
                job.checkpoint = "completed"
                db.commit()
        except Exception as exc:
            db.rollback()
            job = db.get(AnalysisJob, job_id)
            job.attempts = (job.attempts or 0) + 1
            job.status = "failed"
            job.checkpoint = "failed"
            job.error_message = str(exc)
            db.commit()
    elif job.kind.startswith("render_candidate:"):
        try:
            run_render_candidate(job, db, job.kind.split(":", 1)[1])
        except Exception as exc:
            db.rollback()
            job = db.get(AnalysisJob, job_id)
            job.attempts = (job.attempts or 0) + 1
            job.status = "failed"
            job.checkpoint = "failed"
            job.error_message = str(exc)
            db.commit()
    else:
        raise HTTPException(status_code=422, detail=f"Unsupported analysis kind '{job.kind}'")
    db.refresh(job)
    return job
