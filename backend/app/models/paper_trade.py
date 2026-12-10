"""Persistent ledger for practice-account paper trades."""
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, func, text

from app.database import Base


class PaperTrade(Base):
    __tablename__ = "paper_trades"

    id = Column(Integer, primary_key=True)
    signal_id = Column(Integer, ForeignKey("signals.id"), nullable=True)
    strategy_name = Column(String(50), nullable=False)
    symbol = Column(String(50), nullable=False)
    side = Column(String(10), nullable=False)
    requested_entry = Column(Float, nullable=False)
    requested_target = Column(Float, nullable=True)
    actual_fill = Column(Float, nullable=True)
    fill_timestamp = Column(DateTime, nullable=True)
    requested_stop = Column(Float, nullable=False)
    size = Column(Float, nullable=False)
    contract_multiplier = Column(Float, nullable=False, default=1.0)
    risk_pct = Column(Float, nullable=True)
    risk_amount = Column(Float, nullable=True)
    macro_bias = Column(String(20), nullable=True)
    timeframe = Column(String(20), nullable=True)
    source_setup = Column(String(50), nullable=True)
    source_event_id = Column(String(64), nullable=True)
    prop_eligible = Column(Boolean, nullable=False, default=True)
    prop_tag = Column(String(100), nullable=False, default="TAKE TRADE")
    order_id = Column(String(100), nullable=True)
    broker_trade_id = Column(String(100), nullable=True)
    status = Column(String(20), nullable=False, default="pending", index=True)
    exit_price = Column(Float, nullable=True)
    exit_timestamp = Column(DateTime, nullable=True)
    exit_reason = Column(String(30), nullable=True)
    gross_pnl = Column(Float, nullable=True)
    financing = Column(Float, nullable=True)
    commission = Column(Float, nullable=True)
    guaranteed_execution_fee = Column(Float, nullable=True)
    net_pnl = Column(Float, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("uq_paper_trades_signal_id", "signal_id", unique=True),
        Index("uq_paper_trades_broker_trade_id", "broker_trade_id", unique=True),
        Index("uq_paper_trades_source_event_id", "source_event_id", unique=True),
        Index("ix_paper_trades_exit_timestamp", "exit_timestamp"),
    )
