"""Task - A unit of work that can be delegated between agents."""
from sqlalchemy import Column, Integer, String, Text, DateTime, func, ForeignKey
from app.database import Base


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(50), default="pending", nullable=False)  # pending, in_progress, completed, failed, cancelled
    priority = Column(Integer, default=0, nullable=False)  # 0=normal, 1=high, 2=urgent
    department = Column(String(100), nullable=True)
    assigned_agent_id = Column(Integer, ForeignKey("agents.id"), nullable=True)
    created_by_id = Column(Integer, ForeignKey("agents.id"), nullable=True)
    parent_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    payload = Column(Text, nullable=True)  # JSON-serialised input
    result = Column(Text, nullable=True)  # JSON-serialised output
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
