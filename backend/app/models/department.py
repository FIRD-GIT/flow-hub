"""Department - organisational unit that groups agents under FLO."""
from sqlalchemy import Column, Integer, String, Text, DateTime, func
from app.database import Base


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)  # e.g. clipping, jobs, trading, health
    description = Column(Text, nullable=True)
    head_agent_id = Column(Integer, nullable=True)
    status = Column(String(50), default="active", nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
