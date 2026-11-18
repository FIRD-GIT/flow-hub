from typing import Optional

from pydantic import BaseModel


class RenderOutputResponse(BaseModel):
    id: int
    candidate_id: int
    source_path: str
    output_path: str
    style: str
    width: int
    height: int
    duration_ms: int
    audio_present: bool
    source_sha256: Optional[str] = None
    settings_json: str
    status: str
    render_seconds: Optional[float] = None
    error_message: Optional[str] = None

    model_config = {"from_attributes": True}
