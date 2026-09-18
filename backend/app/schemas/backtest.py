from typing import List

from pydantic import BaseModel, Field, field_validator

from app.services.symbols import normalize_symbol


# Canonical research instruments (NDQ, US30, XAUUSD) plus the live-alert
# instruments that the trading subsystem still supports. Historical aliases
# such as NAS100, US100, NDX, DJI, GOLD are accepted and normalised to the
# canonical form by the validator below.
SUPPORTED_BACKTEST_SYMBOLS = {"NDQ", "US30", "XAUUSD", "BTCUSD", "ETHUSD", "EURUSD"}


class BacktestRequest(BaseModel):
    symbols: List[str] = Field(min_length=1, max_length=4)
    timeframe: str = "1h"
    lookback_days: int = Field(default=30, ge=1, le=730)
    initial_capital: float = Field(default=10000, gt=0)
    risk_per_trade_percent: float = Field(default=0.5, gt=0, le=2)
    max_total_risk_percent: float = Field(default=2.0, gt=0, le=10)
    signal_expiry_hours: int = Field(default=24, ge=1, le=168)
    signal_cooldown_minutes: int = Field(default=15, ge=0, le=1440)
    fee_percent_per_side: float = Field(default=0.10, ge=0, le=5)
    slippage_percent_per_side: float = Field(default=0.05, ge=0, le=5)
    require_liquidity_sweep: bool = False

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, values: List[str]) -> List[str]:
        normalized: List[str] = []
        for value in values:
            canonical = normalize_symbol(value)
            if canonical not in SUPPORTED_BACKTEST_SYMBOLS:
                raise ValueError(
                    f"unsupported symbol {value!r}; supported: "
                    f"{', '.join(sorted(SUPPORTED_BACKTEST_SYMBOLS))}"
                )
            normalized.append(canonical)
        if len(set(normalized)) != len(normalized):
            raise ValueError("symbols must not contain duplicates")
        return normalized

    @field_validator("timeframe")
    @classmethod
    def validate_timeframe(cls, value: str) -> str:
        if value not in ("15m", "1h"):
            raise ValueError("only timeframes '15m' and '1h' are supported")
        return value

    @field_validator("max_total_risk_percent")
    @classmethod
    def validate_total_risk(cls, value: float, info) -> float:
        risk = info.data.get("risk_per_trade_percent")
        if risk is not None and value < risk:
            raise ValueError("max_total_risk_percent must be >= risk_per_trade_percent")
        return value