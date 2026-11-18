from typing import Optional

from pydantic import BaseModel, Field


class PublicationRequestCreate(BaseModel):
    render_output_id: int = Field(gt=0)
    platform: str = Field(min_length=1, max_length=100)
    title: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = None
    approval_reference: Optional[str] = Field(default=None, max_length=1000)


class PublicationRequestResponse(PublicationRequestCreate):
    id: int
    status: str
    error_message: Optional[str] = None

    model_config = {"from_attributes": True}
