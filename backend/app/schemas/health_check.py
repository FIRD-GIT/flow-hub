from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional


class HealthCheckBase(BaseModel):
    service_name: str
    service_type: str
    status: str
    last_check: datetime
    response_time_ms: Optional[float] = None
    error_message: Optional[str] = None
    uptime_percent: float = 100.0


class HealthCheckCreate(HealthCheckBase):
    pass


class HealthCheckResponse(HealthCheckBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime