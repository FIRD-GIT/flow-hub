from sqlalchemy import Column, Integer, String, Float, DateTime, Text, func
from app.database import Base


class HealthCheck(Base):
    __tablename__ = "health_checks"
    id = Column(Integer, primary_key=True, index=True)
    service_name = Column(String(255), nullable=False)
    service_type = Column(String(50), nullable=False)
    status = Column(String(20), nullable=False)
    last_check = Column(DateTime, nullable=False)
    response_time_ms = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    uptime_percent = Column(Float, default=100.0)
    created_at = Column(DateTime, server_default=func.now())