from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, func

from app.database import Base


class VisualSignal(Base):
    __tablename__ = "visual_signals"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    timestamp_ms = Column(Integer, nullable=False)
    frame_index = Column(Integer, nullable=False)
    activity_score = Column(Float, nullable=False)
    scene_change_score = Column(Float, nullable=False)
    method = Column(String(100), nullable=False)
    analysis_version = Column(String(100), nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
