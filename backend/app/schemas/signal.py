from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from datetime import datetime
from typing import Optional


class SignalBase(BaseModel):
    symbol: str
    signal_type: str
    entry: float
    stop_loss: float
    take_profit: float
    confidence: float = 0.0
    timestamp: datetime
    outcome: str = "pending"
    smc_reasons: Optional[str] = None

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        # List endpoints filter with upper-cased symbols; store them the same
        # way so a lower-case payload is never unfilterable.
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("symbol must not be empty")
        return normalized

    @field_validator("signal_type")
    @classmethod
    def validate_signal_type(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"long", "short"}:
            raise ValueError("signal_type must be 'long' or 'short'")
        return normalized

    @field_validator("outcome")
    @classmethod
    def validate_outcome(cls, value: str) -> str:
        allowed = {"pending", "won", "lost", "expired", "cancelled"}
        normalized = value.strip().lower()
        if normalized not in allowed:
            raise ValueError(f"outcome must be one of: {', '.join(sorted(allowed))}")
        return normalized

    @model_validator(mode="after")
    def validate_direction_levels(self):
        """Stop/target must sit on the correct side of entry for the direction.

        A long with its stop above entry (or a short with its stop below entry)
        is a data-entry defect that would mislead the Trading page and make the
        outcome evaluator resolve the signal on the first candle. Validation
        only; strategy behaviour is unchanged.
        """
        entry, stop, target = self.entry, self.stop_loss, self.take_profit
        if self.signal_type == "long":
            if not (stop < entry < target):
                raise ValueError(
                    "for a long signal, stop_loss must be below entry and "
                    "take_profit above entry"
                )
        else:
            if not (target < entry < stop):
                raise ValueError(
                    "for a short signal, take_profit must be below entry and "
                    "stop_loss above entry"
                )
        return self


class SignalCreate(SignalBase):
    pass


class SignalUpdate(BaseModel):
    outcome: Optional[str] = None


class SignalResponse(SignalBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime