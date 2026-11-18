from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func

from app.database import Base


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    start_ms = Column(Integer, nullable=False)
    end_ms = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    provider = Column(String(100), nullable=False)
    provider_version = Column(String(100), nullable=False)
    confidence = Column(Float, nullable=True)
    completeness = Column(String(30), nullable=False, default="complete")
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
