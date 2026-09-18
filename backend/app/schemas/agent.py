from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional


class AgentBase(BaseModel):
    name: str
    type: str
    department: Optional[str] = None
    status: str = "active"
    last_active: Optional[datetime] = None
    tasks_completed: int = 0
    success_rate: float = 0.0


class AgentCreate(AgentBase):
    pass


class AgentUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    department: Optional[str] = None
    status: Optional[str] = None
    last_active: Optional[datetime] = None
    tasks_completed: Optional[int] = None
    success_rate: Optional[float] = None


class AgentResponse(AgentBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime