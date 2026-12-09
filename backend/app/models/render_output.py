from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, func

from app.database import Base


class RenderOutput(Base):
    __tablename__ = "render_outputs"

    id = Column(Integer, primary_key=True, index=True)
    candidate_id = Column(Integer, ForeignKey("clip_candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    source_path = Column(String(2000), nullable=False)
    output_path = Column(String(2000), nullable=False, unique=True)
    style = Column(String(50), nullable=False, default="vertical")
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)
    duration_ms = Column(Integer, nullable=False)
    audio_present = Column(Boolean, nullable=False, default=False)
    source_sha256 = Column(String(64), nullable=True)
    settings_json = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, default="completed")
    render_seconds = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    task_id = Column(Integer, nullable=True, index=True)
    qa_status = Column(String(20), nullable=True)
    qa_score = Column(Float, nullable=True)
    approved = Column(Boolean, nullable=False, default=False)
    approved_by = Column(Integer, nullable=True)
    approved_at = Column(DateTime, nullable=True)
