from sqlalchemy import Column, Integer, String, Float, DateTime, Text, func
from app.database import Base


class Signal(Base):
    __tablename__ = "signals"
    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(50), nullable=False)
    signal_type = Column(String(10), nullable=False)
    entry = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=False)
    take_profit = Column(Float, nullable=False)
    confidence = Column(Float, default=0.0)
    timestamp = Column(DateTime, nullable=False)
    outcome = Column(String(20), default="pending")
    smc_reasons = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())