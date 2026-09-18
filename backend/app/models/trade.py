from sqlalchemy import Column, Integer, String, Float, DateTime, Text, func
from app.database import Base


class Trade(Base):
    __tablename__ = "trades"
    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(50), nullable=False)
    signal_type = Column(String(10), nullable=False)
    entry_price = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=False)
    take_profit = Column(Float, nullable=False)
    exit_price = Column(Float, nullable=True)
    outcome = Column(String(20), nullable=True)
    pnl_percent = Column(Float, nullable=True)
    pnl_usd = Column(Float, nullable=True)
    timestamp = Column(DateTime, nullable=False)
    strategy = Column(String(50), default="SMC")
    smc_reasons = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())