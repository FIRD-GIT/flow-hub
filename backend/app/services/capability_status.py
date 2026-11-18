from dataclasses import dataclass

from app.config import settings


@dataclass(frozen=True)
class CapabilityStatus:
    provider: str
    external_provider_enabled: bool
    monthly_budget_usd: float
    live_stream_enabled: bool
    publish_enabled: bool


def get_capability_status() -> CapabilityStatus:
    return CapabilityStatus(
        provider=settings.CLIPPING_PROVIDER,
        external_provider_enabled=(
            settings.CLIPPING_EXTERNAL_PROVIDER_ENABLED
            and settings.CLIPPING_MONTHLY_BUDGET_USD > 0
        ),
        monthly_budget_usd=settings.CLIPPING_MONTHLY_BUDGET_USD,
        live_stream_enabled=settings.CLIPPING_LIVE_STREAM_ENABLED,
        publish_enabled=False,
    )
