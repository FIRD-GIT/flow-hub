from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.models.email_update import EMAIL_CATEGORIES, EMAIL_REVIEW_STATUSES


class EmailUpdateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: Optional[int] = None
    message_id: str
    thread_id: Optional[str] = None
    sender: Optional[str] = None
    subject: Optional[str] = None
    received_at: Optional[datetime] = None
    detected_category: str
    proposed_status: Optional[str] = None
    confidence: Optional[str] = None
    rationale: Optional[str] = None
    review_status: str
    body_excerpt: Optional[str] = None
    discovered_at: Optional[datetime] = None


class EmailUpdateReview(BaseModel):
    review_status: str


class EmailSyncResult(BaseModel):
    checked: int = 0
    suggestions_created: int = 0
    message: str = ""


class GmailSetupStatus(BaseModel):
    configured: bool
    client_id_present: bool
    client_secret_present: bool
    refresh_token_present: bool
    label: Optional[str] = None
    setup_steps: list = []
