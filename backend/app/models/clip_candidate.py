from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, Float, func

from app.database import Base


class ClipCandidate(Base):
    __tablename__ = "clip_candidates"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    start_ms = Column(Integer, nullable=False)
    end_ms = Column(Integer, nullable=False)
    title = Column(String(255), nullable=False)
    reason = Column(Text, nullable=False)
    confidence = Column(Float, nullable=True)
    score = Column(Float, nullable=True)
    score_reasons = Column(Text, nullable=True)
    fused_moment_id = Column(
        Integer,
        ForeignKey("fused_moments.id", ondelete="SET NULL", use_alter=True, name="fk_clip_candidates_fused_moment_id"),
        nullable=True,
        index=True,
    )
    evidence_json = Column(Text, nullable=True)
    context_explanation = Column(Text, nullable=True)
    boundary_rationale = Column(Text, nullable=True)
    uncertainty = Column(Text, nullable=True)
    state = Column(String(30), nullable=False, default="draft")
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
