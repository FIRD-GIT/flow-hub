from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pathlib import Path
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.clip_candidate import ClipCandidate
from app.models.clip_evidence import ClipEvidence
from app.models.transcript_segment import TranscriptSegment
from app.models.media_asset import MediaAsset
from app.models.visual_signal import VisualSignal
from app.models.gameplay_event import GameplayEvent
from app.models.fused_moment import FusedMoment
from app.models.candidate_relation import CandidateRelation
from app.models.candidate_comparison import CandidateComparison
from app.models.analysis_job import AnalysisJob
from app.models.render_output import RenderOutput
from app.models.publication_request import PublicationRequest
from app.models.render_quality_check import RenderQualityCheck
from app.schemas.clipping import (
    ClipCandidateCreate,
    ClipCandidateResponse,
    ClipCandidateReview,
    ClipEvidenceCreate,
    ClipEvidenceResponse,
    TranscriptSegmentCreate,
    TranscriptSegmentResponse,
    MediaAssetCreate,
    MediaAssetResponse,
    VisualSignalResponse,
    GameplayEventResponse,
    FusedMomentResponse,
    CandidateRelationResponse,
    CandidateComparisonCreate,
    CandidateComparisonResponse,
)
from app.schemas.analysis import AnalysisJobResponse
from app.schemas.rendering import RenderOutputResponse
from app.schemas.publication import PublicationRequestCreate, PublicationRequestResponse
from app.services.capability_status import get_capability_status
from app.services.publication import publish_to_tiktok, publish_to_youtube

router = APIRouter()
ALLOWED_STATES = {"draft", "reviewed", "rejected", "exported"}


@router.get("/capabilities")
def get_clipping_capabilities():
    status = get_capability_status()
    return {
        "transcription_provider": status.provider,
        "external_provider_enabled": status.external_provider_enabled,
        "monthly_budget_usd": status.monthly_budget_usd,
        "live_stream_enabled": status.live_stream_enabled,
        "publish_enabled": status.publish_enabled,
        "publish_status": "disabled_until_ready_to_publish_authorization",
    }


@router.post("/publication-requests", response_model=PublicationRequestResponse)
def prepare_publication_request(
    request: PublicationRequestCreate,
    db: Session = Depends(get_db),
):
    if request.platform.lower() not in {"youtube", "tiktok"}:
        raise HTTPException(status_code=422, detail="Platform must be youtube or tiktok")
    if db.get(RenderOutput, request.render_output_id) is None:
        raise HTTPException(status_code=404, detail="Rendered output not found")
    record = PublicationRequest(
        render_output_id=request.render_output_id,
        platform=request.platform,
        title=request.title,
        description=request.description,
        approval_reference=request.approval_reference,
        status="queued",
        error_message=None,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/publication-requests", response_model=List[PublicationRequestResponse])
def list_publication_requests(db: Session = Depends(get_db)):
    return db.query(PublicationRequest).order_by(PublicationRequest.created_at.desc()).all()


@router.post("/publication-requests/{request_id}/publish", response_model=PublicationRequestResponse)
def publish_publication_request(request_id: int, db: Session = Depends(get_db)):
    record = db.get(PublicationRequest, request_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Publication request not found")
    output = db.get(RenderOutput, record.render_output_id)
    if output is None or output.status != "completed":
        raise HTTPException(status_code=409, detail="Completed rendered output is required")
    path = Path(output.output_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Rendered file is unavailable")

    record.status = "uploading"
    record.error_message = None
    db.commit()
    try:
        if record.platform.lower() == "youtube":
            published_url = publish_to_youtube(path, record.title, record.description)
        elif record.platform.lower() == "tiktok":
            published_url = publish_to_tiktok(path, record.title, record.description)
        else:
            raise RuntimeError("Unsupported publication platform")
        record.status = "completed"
        record.error_message = published_url
        db.commit()
        db.refresh(record)
        return record
    except Exception as exc:
        db.rollback()
        record = db.get(PublicationRequest, request_id)
        record.status = "failed"
        record.error_message = str(exc)
        db.commit()
        db.refresh(record)
        return record


@router.get("/render-outputs/{output_id}/quality")
def list_render_quality(output_id: int, db: Session = Depends(get_db)):
    if db.get(RenderOutput, output_id) is None:
        raise HTTPException(status_code=404, detail="Rendered output not found")
    checks = db.query(RenderQualityCheck).filter(
        RenderQualityCheck.render_output_id == output_id
    ).order_by(RenderQualityCheck.created_at.asc()).all()
    return [
        {
            "id": check.id,
            "check_name": check.check_name,
            "status": check.status,
            "measured_value": check.measured_value,
            "message": check.message,
        }
        for check in checks
    ]


@router.post("/assets", response_model=MediaAssetResponse)
def register_asset(asset: MediaAssetCreate, db: Session = Depends(get_db)):
    existing = db.query(MediaAsset).filter(MediaAsset.source_path == asset.source_path).first()
    if existing:
        for field, value in asset.model_dump(exclude_unset=True).items():
            setattr(existing, field, value)
        db.commit()
        db.refresh(existing)
        return existing
    record = MediaAsset(**asset.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/assets", response_model=List[MediaAssetResponse])
def list_assets(db: Session = Depends(get_db)):
    return db.query(MediaAsset).order_by(MediaAsset.created_at.desc(), MediaAsset.id.desc()).all()


@router.post("/candidates", response_model=ClipCandidateResponse)
def create_candidate(candidate: ClipCandidateCreate, db: Session = Depends(get_db)):
    asset = db.get(MediaAsset, candidate.asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Media asset not found")
    if asset.duration_ms is not None and candidate.end_ms > asset.duration_ms:
        raise HTTPException(status_code=422, detail="Clip range exceeds media duration")
    record = ClipCandidate(**candidate.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/candidates", response_model=List[ClipCandidateResponse])
def list_candidates(
    asset_id: Optional[int] = Query(default=None, gt=0),
    state: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(ClipCandidate)
    if asset_id:
        query = query.filter(ClipCandidate.asset_id == asset_id)
    if state:
        if state not in ALLOWED_STATES:
            raise HTTPException(status_code=422, detail=f"Invalid candidate state '{state}'")
        query = query.filter(ClipCandidate.state == state)
    return query.order_by(ClipCandidate.created_at.desc(), ClipCandidate.id.desc()).all()


@router.patch("/candidates/{candidate_id}/review", response_model=ClipCandidateResponse)
def review_candidate(
    candidate_id: int,
    review: ClipCandidateReview,
    db: Session = Depends(get_db),
):
    if review.state not in {"reviewed", "rejected"}:
        raise HTTPException(status_code=422, detail="Review state must be reviewed or rejected")
    candidate = db.get(ClipCandidate, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Clip candidate not found")
    candidate.state = review.state
    db.commit()
    db.refresh(candidate)
    return candidate


@router.post("/evidence", response_model=ClipEvidenceResponse)
def add_evidence(evidence: ClipEvidenceCreate, db: Session = Depends(get_db)):
    candidate = db.get(ClipCandidate, evidence.candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Clip candidate not found")
    if evidence.end_ms > candidate.end_ms or evidence.start_ms < candidate.start_ms:
        raise HTTPException(status_code=422, detail="Evidence range must fit inside candidate range")
    record = ClipEvidence(**evidence.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/evidence", response_model=List[ClipEvidenceResponse])
def list_evidence(
    candidate_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    query = db.query(ClipEvidence)
    if candidate_id:
        query = query.filter(ClipEvidence.candidate_id == candidate_id)
    return query.order_by(ClipEvidence.created_at.asc(), ClipEvidence.id.asc()).all()


@router.post("/transcript-segments", response_model=TranscriptSegmentResponse)
def add_transcript_segment(
    segment: TranscriptSegmentCreate,
    db: Session = Depends(get_db),
):
    asset = db.get(MediaAsset, segment.asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Media asset not found")
    if asset.duration_ms is not None and segment.end_ms > asset.duration_ms:
        raise HTTPException(status_code=422, detail="Transcript range exceeds media duration")
    record = TranscriptSegment(**segment.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/transcript-segments", response_model=List[TranscriptSegmentResponse])
def list_transcript_segments(
    asset_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    query = db.query(TranscriptSegment)
    if asset_id:
        query = query.filter(TranscriptSegment.asset_id == asset_id)
    return query.order_by(TranscriptSegment.start_ms.asc(), TranscriptSegment.id.asc()).all()


@router.get("/visual-signals", response_model=List[VisualSignalResponse])
def list_visual_signals(
    asset_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    query = db.query(VisualSignal)
    if asset_id:
        query = query.filter(VisualSignal.asset_id == asset_id)
    return query.order_by(VisualSignal.timestamp_ms.asc(), VisualSignal.id.asc()).all()


@router.get("/events", response_model=List[GameplayEventResponse])
def list_gameplay_events(
    asset_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    query = db.query(GameplayEvent)
    if asset_id:
        query = query.filter(GameplayEvent.asset_id == asset_id)
    return query.order_by(GameplayEvent.start_ms.asc(), GameplayEvent.id.asc()).all()


@router.get("/fused-moments", response_model=List[FusedMomentResponse])
def list_fused_moments(
    asset_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    query = db.query(FusedMoment)
    if asset_id:
        query = query.filter(FusedMoment.asset_id == asset_id)
    return query.order_by(FusedMoment.start_ms.asc(), FusedMoment.id.asc()).all()


@router.get("/candidate-relations", response_model=List[CandidateRelationResponse])
def list_candidate_relations(db: Session = Depends(get_db)):
    return db.query(CandidateRelation).order_by(CandidateRelation.similarity.desc()).all()


@router.post("/candidate-comparisons", response_model=CandidateComparisonResponse)
def record_candidate_comparison(
    comparison: CandidateComparisonCreate,
    db: Session = Depends(get_db),
):
    if db.get(ClipCandidate, comparison.candidate_id) is None:
        raise HTTPException(status_code=404, detail="Clip candidate not found")
    existing = db.query(CandidateComparison).filter(
        CandidateComparison.comparison_id == comparison.comparison_id,
        CandidateComparison.candidate_id == comparison.candidate_id,
    ).first()
    if existing:
        for field, value in comparison.model_dump().items():
            setattr(existing, field, value)
        db.commit()
        db.refresh(existing)
        return existing
    record = CandidateComparison(**comparison.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/candidate-comparisons", response_model=List[CandidateComparisonResponse])
def list_candidate_comparisons(
    comparison_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(CandidateComparison)
    if comparison_id:
        query = query.filter(CandidateComparison.comparison_id == comparison_id)
    return query.order_by(CandidateComparison.rank.asc(), CandidateComparison.id.asc()).all()


@router.post("/candidates/{candidate_id}/render", response_model=AnalysisJobResponse)
def create_render_job(
    candidate_id: int,
    style: str = Query(default="story"),
    db: Session = Depends(get_db),
):
    candidate = db.get(ClipCandidate, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Clip candidate not found")
    if style not in {"story", "fast", "cinematic"}:
        raise HTTPException(status_code=422, detail="Unsupported editorial style")
    key = f"render-{candidate_id}-vertical-{style}-v3"
    existing = db.query(AnalysisJob).filter(AnalysisJob.idempotency_key == key).first()
    if existing:
        return existing
    job = AnalysisJob(
        asset_id=candidate.asset_id,
        candidate_id=candidate_id,
        kind=f"render_candidate:{style}",
        idempotency_key=key,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("/render-outputs", response_model=List[RenderOutputResponse])
def list_render_outputs(
    candidate_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    query = db.query(RenderOutput)
    if candidate_id:
        query = query.filter(RenderOutput.candidate_id == candidate_id)
    return query.order_by(RenderOutput.created_at.desc(), RenderOutput.id.desc()).all()


@router.get("/render-outputs/{output_id}/file")
def get_render_file(output_id: int, db: Session = Depends(get_db)):
    output = db.get(RenderOutput, output_id)
    if output is None or output.status != "completed":
        raise HTTPException(status_code=404, detail="Rendered output not found")
    path = Path(output.output_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Rendered file is unavailable")
    return FileResponse(path, media_type="video/mp4", filename=path.name)
