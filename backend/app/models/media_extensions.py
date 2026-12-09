"""Additional media pipeline records introduced after the 022 lineage."""
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
    ForeignKey,
    func,
)

from app.database import Base


class PostizSchedule(Base):
    __tablename__ = "postiz_schedules"
    __table_args__ = (
        UniqueConstraint("publication_request_id", name="uq_postiz_schedule_publication"),
        UniqueConstraint(
            "render_output_id", "integration_id",
            name="uq_postiz_schedule_render_integration",
        ),
    )

    id = Column(Integer, primary_key=True)
    publication_request_id = Column(
        Integer, ForeignKey("publication_requests.id", ondelete="CASCADE"), nullable=False
    )
    render_output_id = Column(Integer, ForeignKey("render_outputs.id"), nullable=False)
    integration_id = Column(String, nullable=False)
    postiz_post_id = Column(String, nullable=True, unique=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String, nullable=False, default="submitting")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class ClipStreamWatch(Base):
    __tablename__ = "clip_stream_watchers"
    __table_args__ = (
        UniqueConstraint("channel_url", name="uq_clip_stream_watcher_channel_url"),
    )

    id = Column(Integer, primary_key=True)
    platform = Column(String, nullable=False)
    channel_url = Column(String, nullable=False)
    channel_name = Column(String, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    status = Column(String, nullable=False, default="offline")
    current_stream_id = Column(String, nullable=True)
    current_title = Column(String, nullable=True)
    rights_holder = Column(String, nullable=True)
    permission_reference = Column(String, nullable=True)
    started_at = Column(DateTime, nullable=True)
    last_checked_at = Column(DateTime, nullable=True)
    offline_checks = Column(Integer, nullable=False, default=0)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
