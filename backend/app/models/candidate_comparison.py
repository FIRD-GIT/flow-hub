from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func

from app.database import Base


class CandidateComparison(Base):
    __tablename__ = "candidate_comparisons"
    __table_args__ = (
        UniqueConstraint("comparison_id", "candidate_id", name="uq_candidate_comparison_vote"),
    )

    id = Column(Integer, primary_key=True, index=True)
    comparison_id = Column(String(100), nullable=False, index=True)
    candidate_id = Column(Integer, ForeignKey("clip_candidates.id", ondelete="CASCADE"), nullable=False)
    rank = Column(Integer, nullable=True)
    preference = Column(String(30), nullable=False)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
