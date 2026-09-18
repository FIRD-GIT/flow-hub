from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.models.opportunity import OPPORTUNITY_STATUSES


class OpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    title: str
    url: Optional[str] = None
    source: str
    external_id: str
    location: Optional[str] = None
    department: Optional[str] = None
    posted_at: Optional[datetime] = None
    discovered_at: Optional[datetime] = None
    match_reason: Optional[str] = None
    status: str
    raw_description: Optional[str] = None


class OpportunityStatusUpdate(BaseModel):
    status: str


class OpportunityConvertedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    role: str
    url: Optional[str] = None
    source: str
    location: Optional[str] = None
    status: str
    job_id: int


class RefreshCounters(BaseModel):
    fetched: int = 0
    inserted: int = 0
    skipped_existing: int = 0
    skipped_no_match: int = 0
    malformed: int = 0
    boards: int = 0


class SourcesStatus(BaseModel):
    greenhouse_boards: list = []
    greenhouse_count: int = 0
    allowlist_file: str = ""
    allowlist_override: Optional[str] = None
