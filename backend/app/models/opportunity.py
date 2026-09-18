"""Opportunity - a job-discovery record in the review inbox.

Deliberately separate from the Job application model: opportunities are
harvested postings awaiting human review. No application record is created
and no application is automated unless the user explicitly converts one.
"""
import logging
from sqlalchemy import Column, Integer, String, DateTime, Text, UniqueConstraint, func

from app.database import Base

logger = logging.getLogger("flow.discovery")


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        # Dedupe harvested postings per source. external_id is the upstream
        # posting id (e.g. Greenhouse job id) so re-runs are idempotent.
        UniqueConstraint("source", "external_id", name="uq_opportunity_source_external_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company = Column(String(255), nullable=False)
    title = Column(String(500), nullable=False)
    url = Column(String(1000), nullable=True)
    source = Column(String(100), nullable=False)
    external_id = Column(String(255), nullable=False)
    location = Column(String(255), nullable=True)
    department = Column(String(255), nullable=True)
    posted_at = Column(DateTime, nullable=True)
    discovered_at = Column(DateTime, server_default=func.now(), nullable=False)
    match_reason = Column(Text, nullable=True)
    # new | reviewing | saved | dismissed | converted
    status = Column(String(50), default="new", nullable=False)
    raw_description = Column(Text, nullable=True)

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return f"<Opportunity {self.id} {self.company} - {self.title} ({self.status})>"


OPPORTUNITY_STATUSES = ("new", "reviewing", "saved", "dismissed", "converted")

DISCOVERY_MATCH_KEYWORDS = (
    "graduate",
    "software",
    "engineer",
    "platform",
    "devops",
    "infrastructure",
)
DISCOVERY_TARGET_LOCATION = "London"
