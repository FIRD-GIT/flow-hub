from sqlalchemy import Column, Integer, String, Float, DateTime, Text, func, JSON
from app.database import Base


class Signal(Base):
    __tablename__ = "signals"
    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(50), nullable=False)
    signal_type = Column(String(10), nullable=False)
    entry = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=False)
    take_profit = Column(Float, nullable=True)  # C2 time-based exit has no fixed target
    confidence = Column(Float, default=0.0)
    strategy_name = Column(String(50), nullable=True)
    reasons = Column(JSON, nullable=True)
    timestamp = Column(DateTime, nullable=False, server_default=func.now())
    outcome = Column(String(20), default="pending")
    smc_reasons = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())