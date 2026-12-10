"""Persisted runtime controls for the simulated paper account."""
from sqlalchemy import Column, DateTime, Float, Integer, func

from app.database import Base


class PaperRiskConfig(Base):
    __tablename__ = "paper_risk_config"

    id = Column(Integer, primary_key=True)
    risk_pct = Column(Float, nullable=False)
    starting_balance = Column(Float, nullable=False)
    max_daily_losses = Column(Integer, nullable=False)
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
