from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func

from app.database import Base


class GameplayEvent(Base):
    __tablename__ = "gameplay_events"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    analysis_job_id = Column(Integer, ForeignKey("analysis_jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    start_ms = Column(Integer, nullable=False)
    end_ms = Column(Integer, nullable=False)
    category = Column(String(100), nullable=False, default="unknown")
    confidence = Column(Float, nullable=False, default=0.0)
    evidence_type = Column(String(100), nullable=False)
    detection_method = Column(String(100), nullable=False)
    analysis_version = Column(String(100), nullable=False)
    uncertainty = Column(Text, nullable=True)
    context_before_ms = Column(Integer, nullable=True)
    context_after_ms = Column(Integer, nullable=True)
    reviewer_decision = Column(String(30), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
