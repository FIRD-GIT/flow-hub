from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func

from app.database import Base


class RenderQualityCheck(Base):
    __tablename__ = "render_quality_checks"

    id = Column(Integer, primary_key=True, index=True)
    render_output_id = Column(Integer, ForeignKey("render_outputs.id", ondelete="CASCADE"), nullable=False, index=True)
    check_name = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False)
    measured_value = Column(String(255), nullable=True)
    message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
