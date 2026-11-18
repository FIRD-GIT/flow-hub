from sqlalchemy import Column, Integer, String, Float, DateTime, func, Text
from app.database import Base


class Agent(Base):
    __tablename__ = "agents"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    type = Column(String(50), nullable=False)
    department = Column(String(100), nullable=True)
    status = Column(String(50), default="active")
    last_active = Column(DateTime, nullable=True)
    tasks_completed = Column(Integer, default=0)
    success_rate = Column(Float, default=0.0)
    capabilities = Column(Text, nullable=True)  # JSON-serialised capabilities
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())