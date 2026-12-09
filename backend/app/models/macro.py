"""Persisted macro evidence and non-actionable research context."""
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)

from app.database import Base


class MacroObservation(Base):
    __tablename__ = "macro_observations"
    __table_args__ = (
        UniqueConstraint(
            "source", "series", "observed_at",
            name="uq_macro_observation_source_series_time",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String(50), nullable=False, index=True)
    series = Column(String(255), nullable=False)
    value = Column(Float, nullable=True)
    unit = Column(String(50), nullable=True)
    observed_at = Column(DateTime(timezone=True), nullable=False, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    fetched_at = Column(DateTime(timezone=True), nullable=False)
    source_url = Column(String(500), nullable=False)
    quality = Column(String(50), nullable=False)
    payload = Column(JSON, nullable=True)


class MacroCalendarEvent(Base):
    __tablename__ = "macro_calendar_events"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_macro_calendar_source_external"),
    )

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String(50), nullable=False, index=True)
    external_id = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    country = Column(String(10), nullable=True)
    impact = Column(String(30), nullable=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=True, index=True)
    scheduled_date = Column(String(10), nullable=False)
    scheduled_time = Column(String(30), nullable=True)
    actual = Column(String(100), nullable=True)
    forecast = Column(String(100), nullable=True)
    previous = Column(String(100), nullable=True)
    fetched_at = Column(DateTime(timezone=True), nullable=False)
    source_url = Column(String(500), nullable=False)
    payload = Column(JSON, nullable=True)


class MacroSourceStatus(Base):
    __tablename__ = "macro_source_status"

    source = Column(String(50), primary_key=True)
    status = Column(String(30), nullable=False)
    checked_at = Column(DateTime(timezone=True), nullable=False)
    succeeded_at = Column(DateTime(timezone=True), nullable=True)
    records_count = Column(Integer, nullable=False, default=0)
    error_code = Column(String(50), nullable=True)


class MacroBrief(Base):
    __tablename__ = "macro_briefs"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(20), nullable=False, index=True)
    bias = Column(String(20), nullable=False)
    regime = Column(String(30), nullable=False)
    status = Column(String(30), nullable=False)
    summary = Column(Text, nullable=False)
    evidence = Column(JSON, nullable=False)
    missing_inputs = Column(JSON, nullable=False)
    generated_at = Column(DateTime(timezone=True), nullable=False, index=True)
    valid_until = Column(DateTime(timezone=True), nullable=False)
    model = Column(String(150), nullable=False)
    trigger_levels = Column(JSON, nullable=True)
    invalidation = Column(Text, nullable=True)
    actionable = Column(Boolean, nullable=False, default=False)
