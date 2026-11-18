from dataclasses import dataclass


@dataclass(frozen=True)
class ExternalTranscriptionProvider:
    name: str
    enabled: bool
    monthly_budget_usd: float


def resolve_external_provider(
    requested_provider: str,
    enabled: bool,
    monthly_budget_usd: float,
) -> ExternalTranscriptionProvider:
    if monthly_budget_usd <= 0:
        raise RuntimeError("External transcription requires a positive monthly budget")
    if not enabled:
        raise RuntimeError("External transcription provider is disabled")
    if not requested_provider or requested_provider == "local":
        raise RuntimeError("No external provider was selected")
    return ExternalTranscriptionProvider(
        name=requested_provider,
        enabled=True,
        monthly_budget_usd=monthly_budget_usd,
    )
