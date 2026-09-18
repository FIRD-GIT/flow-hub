from pydantic import BaseModel, ConfigDict, field_validator
from datetime import datetime
from typing import Optional


class TradeBase(BaseModel):
    symbol: str
    signal_type: str
    entry_price: float
    stop_loss: float
    take_profit: float
    exit_price: Optional[float] = None
    outcome: Optional[str] = None
    pnl_percent: Optional[float] = None
    pnl_usd: Optional[float] = None
    timestamp: datetime
    strategy: str = "SMC"
    smc_reasons: Optional[str] = None

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        # Match Signal symbol normalisation so trade/signal joins and filters
        # behave consistently regardless of payload casing.
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("symbol must not be empty")
        return normalized


class TradeCreate(TradeBase):
    pass


class TradeUpdate(BaseModel):
    exit_price: Optional[float] = None
    outcome: Optional[str] = None
    pnl_percent: Optional[float] = None
    pnl_usd: Optional[float] = None


class TradeResponse(TradeBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
