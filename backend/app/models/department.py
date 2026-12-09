"""Department - organisational unit that groups agents under FLO."""
from sqlalchemy import Column, ForeignKey, Index, Integer, String, Text, DateTime, UniqueConstraint, func
from app.database import Base


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("name", name="departments_name_key"),
        Index("ix_departments_name", "name", unique=True),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)  # e.g. clipping, jobs, trading, health
    description = Column(Text, nullable=True)
    head_agent_id = Column(Integer, ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(50), default="active", nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
