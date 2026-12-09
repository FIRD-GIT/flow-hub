"""Persistent ledger for practice-account paper trades."""
from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, String, func, text

from app.database import Base


class PaperTrade(Base):
    __tablename__ = "paper_trades"

    id = Column(Integer, primary_key=True)
    signal_id = Column(Integer, ForeignKey("signals.id"), nullable=True)
    strategy_name = Column(String(50), nullable=False)
    symbol = Column(String(50), nullable=False)
    side = Column(String(10), nullable=False)
    requested_entry = Column(Float, nullable=False)
    actual_fill = Column(Float, nullable=True)
    fill_timestamp = Column(DateTime, nullable=True)
    requested_stop = Column(Float, nullable=False)
    size = Column(Float, nullable=False)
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
        Index(
            "uq_paper_trades_active_strategy",
            "strategy_name",
            unique=True,
            sqlite_where=text("status IN ('pending', 'open')"),
            postgresql_where=text("status IN ('pending', 'open')"),
        ),
    )
