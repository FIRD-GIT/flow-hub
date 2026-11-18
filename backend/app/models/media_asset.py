from sqlalchemy import Column, Date, DateTime, Integer, String, Text, func

from app.database import Base


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id = Column(Integer, primary_key=True, index=True)
    source_path = Column(String(2000), nullable=False, unique=True)
    sha256 = Column(String(64), nullable=True)
    mime_type = Column(String(255), nullable=True)
    size_bytes = Column(Integer, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    container = Column(String(100), nullable=True)
    audio_codec = Column(String(100), nullable=True)
    video_codec = Column(String(100), nullable=True)
    status = Column(String(30), nullable=False, default="registered")
    rights_status = Column(String(30), nullable=False, default="unknown")
    rights_holder = Column(String(255), nullable=True)
    permission_reference = Column(String(1000), nullable=True)
    retention_policy = Column(String(100), nullable=True)
    retention_until = Column(Date, nullable=True)
    rights_notes = Column(Text, nullable=True)
    source_type = Column(String(30), nullable=False, default="recorded")
    source_url = Column(String(2000), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
