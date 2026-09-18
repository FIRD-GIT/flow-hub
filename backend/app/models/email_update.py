"""EmailUpdate - a reviewable status-change suggestion mined from Gmail.

Safety invariants encoded here:
- job_id is nullable: unmatched emails stay pending for manual linking.
- review_status starts as 'pending'; the Job status is NEVER changed by the
  sync itself. Only an explicit approve action mutates the tracked Job.
- Only the minimum metadata/content needed for processing is stored.
"""
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, UniqueConstraint, func

from app.database import Base


class EmailUpdate(Base):
    __tablename__ = "email_updates"
    __table_args__ = (
        # One suggestion per Gmail message; sync re-runs are idempotent.
        UniqueConstraint("message_id", name="uq_email_update_message_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    # Nullable FK: emails we cannot confidently link remain unmatched.
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=True, index=True)
    message_id = Column(String(255), nullable=False, index=True)
    thread_id = Column(String(255), nullable=True)
    sender = Column(String(500), nullable=True)
    subject = Column(String(1000), nullable=True)
    received_at = Column(DateTime, nullable=True)
    # confirmation | assessment | interview | rejection | offer |
    # action_required | other
    detected_category = Column(String(50), nullable=False)
    # The status we propose applying to the Job (same vocabulary as Job.status)
    proposed_status = Column(String(50), nullable=True)
    # 0.0 - 1.0 explainable confidence for the job match
    confidence = Column(String(10), nullable=True)
    # Human-readable evidence list stored as newline-separated bullet points
    rationale = Column(Text, nullable=True)
    # pending | approved | dismissed
    review_status = Column(String(50), default="pending", nullable=False)
    # Short plain-text excerpt only (never full body dumps)
    body_excerpt = Column(Text, nullable=True)
    discovered_at = Column(DateTime, server_default=func.now(), nullable=False)


EMAIL_CATEGORIES = (
    "confirmation",
    "assessment",
    "interview",
    "rejection",
    "offer",
    "action_required",
    "other",
)

EMAIL_REVIEW_STATUSES = ("pending", "approved", "dismissed")
