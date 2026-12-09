"""TaskActivity - Audit trail for task state changes and assignments."""
from sqlalchemy import Column, Integer, String, Text, DateTime, func, ForeignKey
from app.database import Base


class TaskActivity(Base):
    __tablename__ = "task_activities"

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(Integer, ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(100), nullable=False)  # created, assigned, started, completed, failed, cancelled, commented
    details = Column(Text, nullable=False)
    timestamp = Column(DateTime, server_default=func.now(), nullable=False)
