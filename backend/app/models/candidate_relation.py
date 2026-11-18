from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func

from app.database import Base


class CandidateRelation(Base):
    __tablename__ = "candidate_relations"
    __table_args__ = (
        UniqueConstraint("candidate_a_id", "candidate_b_id", "analysis_version", name="uq_candidate_relation_pair"),
    )

    id = Column(Integer, primary_key=True, index=True)
    candidate_a_id = Column(Integer, ForeignKey("clip_candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_b_id = Column(Integer, ForeignKey("clip_candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    relation_type = Column(String(30), nullable=False)
    similarity = Column(Float, nullable=False)
    reasons = Column(Text, nullable=False)
    analysis_version = Column(String(100), nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
