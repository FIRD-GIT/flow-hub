from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func

from app.database import Base


class PublicationRequest(Base):
    __tablename__ = "publication_requests"

    id = Column(Integer, primary_key=True, index=True)
    render_output_id = Column(Integer, ForeignKey("render_outputs.id", ondelete="CASCADE"), nullable=False, index=True)
    platform = Column(String(100), nullable=False)
    status = Column(String(30), nullable=False, default="prepared")
    title = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    approval_reference = Column(String(1000), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
