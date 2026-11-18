from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func

from app.database import Base


class ClipEvidence(Base):
    __tablename__ = "clip_evidence"

    id = Column(Integer, primary_key=True, index=True)
    candidate_id = Column(Integer, ForeignKey("clip_candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    start_ms = Column(Integer, nullable=False)
    end_ms = Column(Integer, nullable=False)
    source = Column(String(100), nullable=False)
    label = Column(String(255), nullable=False)
    explanation = Column(Text, nullable=True)
    confidence = Column(Float, nullable=True)
    analysis_version = Column(String(100), nullable=False, default="manual")
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
