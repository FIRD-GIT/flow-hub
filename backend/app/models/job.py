from sqlalchemy import Column, Integer, String, DateTime, Text, func
from app.database import Base


class Job(Base):
    __tablename__ = "jobs"
    id = Column(Integer, primary_key=True, index=True)
    company = Column(String(255), nullable=False)
    role = Column(String(255), nullable=False)
    date_applied = Column(DateTime, nullable=True)
    status = Column(String(50), default="saved", nullable=False)
    interview_dates = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    source = Column(String(100), nullable=False)
    url = Column(String(500), nullable=True)
    salary = Column(String(100), nullable=True)
    location = Column(String(255), nullable=True)
    job_url = Column(String(500), nullable=True)
    deadline = Column(DateTime, nullable=True)
    next_action_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())