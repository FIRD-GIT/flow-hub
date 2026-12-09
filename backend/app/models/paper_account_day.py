"""Daily starting-NAV snapshot for paper-account loss limits."""
from sqlalchemy import Column, Date, DateTime, Float, func

from app.database import Base


class PaperAccountDay(Base):
    __tablename__ = "paper_account_days"

    day = Column(Date, primary_key=True)
    starting_nav = Column(Float, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
