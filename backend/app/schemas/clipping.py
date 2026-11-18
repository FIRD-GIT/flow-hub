from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, model_validator


class MediaAssetCreate(BaseModel):
    source_path: str = Field(min_length=1, max_length=2000)
    sha256: Optional[str] = Field(default=None, min_length=64, max_length=64)
    mime_type: Optional[str] = Field(default=None, max_length=255)
    size_bytes: Optional[int] = Field(default=None, ge=0)
    duration_ms: Optional[int] = Field(default=None, gt=0)
    container: Optional[str] = Field(default=None, max_length=100)
    audio_codec: Optional[str] = Field(default=None, max_length=100)
    video_codec: Optional[str] = Field(default=None, max_length=100)
    rights_status: str = Field(default="unknown", pattern="^(unknown|owned|licensed|authorized|blocked)$")
    rights_holder: Optional[str] = Field(default=None, max_length=255)
    permission_reference: Optional[str] = Field(default=None, max_length=1000)
    retention_policy: Optional[str] = Field(default=None, max_length=100)
    retention_until: Optional[date] = None
    rights_notes: Optional[str] = None
    source_type: str = Field(default="recorded", pattern="^(recorded|live)$")
    source_url: Optional[str] = Field(default=None, max_length=2000)


class MediaAssetResponse(MediaAssetCreate):
    id: int
    status: str

    model_config = {"from_attributes": True}


class ClipCandidateCreate(BaseModel):
    asset_id: int = Field(gt=0)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=255)
    reason: str = Field(min_length=1)
    confidence: Optional[float] = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def validate_range(self):
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must be greater than start_ms")
        return self


class ClipCandidateReview(BaseModel):
    state: str


class ClipCandidateResponse(ClipCandidateCreate):
    id: int
    state: str
    score: Optional[float] = None
    score_reasons: Optional[str] = None
    fused_moment_id: Optional[int] = None
    evidence_json: Optional[str] = None
    context_explanation: Optional[str] = None
    boundary_rationale: Optional[str] = None
    uncertainty: Optional[str] = None

    model_config = {"from_attributes": True}


class ClipEvidenceCreate(BaseModel):
    candidate_id: int = Field(gt=0)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    source: str = Field(min_length=1, max_length=100)
    label: str = Field(min_length=1, max_length=255)
    explanation: Optional[str] = None
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    analysis_version: str = Field(default="manual", min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_range(self):
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must be greater than start_ms")
        return self


class ClipEvidenceResponse(ClipEvidenceCreate):
    id: int

    model_config = {"from_attributes": True}


class TranscriptSegmentCreate(BaseModel):
    asset_id: int = Field(gt=0)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1)
    provider: str = Field(min_length=1, max_length=100)
    provider_version: str = Field(min_length=1, max_length=100)
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    completeness: str = Field(default="complete", pattern="^(complete|partial)$")

    @model_validator(mode="after")
    def validate_range(self):
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must be greater than start_ms")
        return self


class TranscriptSegmentResponse(TranscriptSegmentCreate):
    id: int

    model_config = {"from_attributes": True}


class VisualSignalResponse(BaseModel):
    id: int
    asset_id: int
    timestamp_ms: int
    frame_index: int
    activity_score: float
    scene_change_score: float
    method: str
    analysis_version: str

    model_config = {"from_attributes": True}


class GameplayEventResponse(BaseModel):
    id: int
    asset_id: int
    analysis_job_id: Optional[int] = None
    start_ms: int
    end_ms: int
    category: str
    confidence: float
    evidence_type: str
    detection_method: str
    analysis_version: str
    uncertainty: Optional[str] = None
    context_before_ms: Optional[int] = None
    context_after_ms: Optional[int] = None
    reviewer_decision: Optional[str] = None

    model_config = {"from_attributes": True}


class FusedMomentResponse(BaseModel):
    id: int
    asset_id: int
    analysis_job_id: Optional[int] = None
    start_ms: int
    end_ms: int
    evidence_json: str
    context_explanation: str
    boundary_rationale: str
    confidence: float
    uncertainty: Optional[str] = None
    analysis_version: str

    model_config = {"from_attributes": True}


class RenderQualityCheckResponse(BaseModel):
    id: int
    render_output_id: int
    check_name: str
    status: str
    measured_value: Optional[str] = None
    message: Optional[str] = None

    model_config = {"from_attributes": True}


class CandidateRelationResponse(BaseModel):
    id: int
    candidate_a_id: int
    candidate_b_id: int
    relation_type: str
    similarity: float
    reasons: str
    analysis_version: str

    model_config = {"from_attributes": True}


class CandidateComparisonCreate(BaseModel):
    comparison_id: str = Field(min_length=1, max_length=100)
    candidate_id: int = Field(gt=0)
    rank: Optional[int] = Field(default=None, ge=1)
    preference: str = Field(min_length=1, max_length=30)
    reason: Optional[str] = None


class CandidateComparisonResponse(CandidateComparisonCreate):
    id: int

    model_config = {"from_attributes": True}
