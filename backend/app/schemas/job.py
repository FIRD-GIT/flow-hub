from pydantic import BaseModel, ConfigDict, field_validator
from datetime import datetime
from typing import Optional


class JobBase(BaseModel):
    company: str
    role: str
    date_applied: Optional[datetime] = None
    status: str = "saved"
    interview_dates: Optional[str] = None
    notes: Optional[str] = None
    source: str
    url: Optional[str] = None
    job_url: Optional[str] = None
    salary: Optional[str] = None
    location: Optional[str] = None
    deadline: Optional[datetime] = None
    next_action_at: Optional[datetime] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in JOB_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(JOB_STATUSES)}")
        return value


class JobCreate(JobBase):
    model_config = ConfigDict(extra="forbid")


class JobUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company: Optional[str] = None
    role: Optional[str] = None
    date_applied: Optional[datetime] = None
    status: Optional[str] = None
    interview_dates: Optional[str] = None
    notes: Optional[str] = None
    source: Optional[str] = None
    url: Optional[str] = None
    job_url: Optional[str] = None
    salary: Optional[str] = None
    location: Optional[str] = None
    deadline: Optional[datetime] = None
    next_action_at: Optional[datetime] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in JOB_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(JOB_STATUSES)}")
        return value


class JobResponse(JobBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime

    @property
    def job_url_value(self) -> Optional[str]:
        return self.job_url or self.url


JOB_STATUSES = (
    "saved",
    "applied",
    "assessment",
    "interview",
    "offer",
    "rejected",
    "withdrawn",
)