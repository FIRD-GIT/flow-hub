from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func

from app.database import Base


class FusedMoment(Base):
    __tablename__ = "fused_moments"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    analysis_job_id = Column(
        Integer,
        ForeignKey("analysis_jobs.id", ondelete="SET NULL", use_alter=True, name="fk_fused_moments_analysis_job_id"),
        nullable=True,
        index=True,
    )
    start_ms = Column(Integer, nullable=False)
    end_ms = Column(Integer, nullable=False)
    evidence_json = Column(Text, nullable=False)
    context_explanation = Column(Text, nullable=False)
    boundary_rationale = Column(Text, nullable=False)
    confidence = Column(Float, nullable=False)
    uncertainty = Column(Text, nullable=True)
    analysis_version = Column(String(100), nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
