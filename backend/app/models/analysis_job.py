from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func

from app.database import Base


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_analysis_job_idempotency_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_id = Column(
        Integer,
        ForeignKey("clip_candidates.id", ondelete="SET NULL", use_alter=True, name="fk_analysis_jobs_candidate_id"),
        nullable=True,
    )
    kind = Column(String(100), nullable=False, default="local_vod_processing")
    status = Column(String(30), nullable=False, default="queued")
    checkpoint = Column(String(255), nullable=False, default="created")
    attempts = Column(Integer, nullable=False, default=0)
    idempotency_key = Column(String(255), nullable=False)
    task_id = Column(Integer, nullable=True, index=True)
    progress = Column(Integer, nullable=False, default=0)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
