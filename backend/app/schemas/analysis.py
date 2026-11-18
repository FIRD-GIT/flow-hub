from typing import Optional

from pydantic import BaseModel, Field


class AnalysisJobCreate(BaseModel):
    asset_id: int = Field(gt=0)
    kind: str = Field(default="local_vod_processing", min_length=1, max_length=100)
    idempotency_key: str = Field(min_length=1, max_length=255)


class AnalysisJobResponse(AnalysisJobCreate):
    id: int
    candidate_id: int | None = None
    status: str
    checkpoint: str
    attempts: int
    error_message: Optional[str] = None

    model_config = {"from_attributes": True}
