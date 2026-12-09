"""Pydantic models for instrument profiles.

Instrument profiles define per-instrument execution assumptions (costs,
session windows, risk limits) that the backtest engine and risk engine consume.
They are loaded from ``backend/app/config/instrument_profiles.json``.
"""
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Any


class InstrumentSessionWindow(BaseModel):
    """A single time-of-day window during which signals for an instrument are valid."""

    start: str
    end: str
    timezone: str = "UTC"

    @model_validator(mode="before")
    @classmethod
    def parse_window_string(cls, value: Any) -> Any:
        if isinstance(value, str):
            parts = value.split("-")
            if len(parts) == 2:
                return {"start": parts[0], "end": parts[1], "timezone": "UTC"}
        return value

    @field_validator("start", "end")
    @classmethod
    def valid_time(cls, value: str) -> str:
        if value == "24:00":
            return "23:59"
        return value

    def contains(self, minute_of_day: int) -> bool:
        """Return True if a minute-of-day timestamp falls inside this window."""
        start = _parse_clock(self.start)
        end = _parse_clock(self.end)
        if start < end:
            return start <= minute_of_day <= end if self.end == "23:59" else start <= minute_of_day < end
        # Overnight windows (e.g. 22:00-06:00) wrap around midnight.
        return minute_of_day >= start or minute_of_day < end


class InstrumentProfile(BaseModel):
    """Execution assumptions for a single instrument."""

    name: str
    symbol: str = ""
    asset_class: Literal["crypto", "forex", "metals", "index", "commodity"]
    source: str
    quote_currency: str
    fee_percent_per_side: float = Field(ge=0, le=5)
    slippage_percent_per_side: float = Field(ge=0, le=5)
    risk_percent_per_trade: float = Field(ge=0, le=5)
    max_concurrent_open_risk_percent: float = Field(ge=0, le=10)
    point_value: float = Field(ge=0)
    session_windows: List[InstrumentSessionWindow] = Field(min_length=1)
    session_name: str = Field(min_length=1)

    @model_validator(mode="after")
    def ensure_symbol_set(self) -> "InstrumentProfile":
        if not self.symbol:
            self.symbol = self.name
        return self

    @property
    def session_names(self) -> List[str]:
        """All session names this instrument is allowed to trade (UTC)."""
        return [window.start + "-" + window.end for window in self.session_windows]

    def is_session_allowed(self, minute_of_day: int) -> bool:
        """Return whether a UTC minute-of-day is inside an allowed session window."""
        return any(window.contains(minute_of_day) for window in self.session_windows)


class InstrumentProfiles(BaseModel):
    """Registry of instrument profiles keyed by symbol."""

    profiles: Dict[str, InstrumentProfile]

    @field_validator("profiles")
    @classmethod
    def validate_symbols(cls, value: Dict[str, InstrumentProfile]) -> Dict[str, InstrumentProfile]:
        normalized = {symbol.upper(): profile for symbol, profile in value.items()}
        if not normalized:
            raise ValueError("at least one instrument profile is required")
        return normalized

    def get(self, symbol: str) -> InstrumentProfile:
        return self.profiles[symbol.upper()]

    def __getitem__(self, symbol: str) -> InstrumentProfile:
        return self.get(symbol)

    def __contains__(self, symbol: str) -> bool:
        return symbol.upper() in self.profiles


@dataclass(frozen=True)
class InstrumentProfileSet:
    """Immutable collection of instrument profiles loaded from JSON."""

    profiles: Dict[str, InstrumentProfile]

    def get(self, symbol: str) -> InstrumentProfile:
        return self.profiles[symbol.upper()]

    def __getitem__(self, symbol: str) -> InstrumentProfile:
        return self.get(symbol)

    def __contains__(self, symbol: str) -> bool:
        return symbol.upper() in self.profiles

    def __iter__(self):
        return iter(self.profiles)

    def items(self):
        return self.profiles.items()

    def keys(self):
        return self.profiles.keys()

    def to_manifest(self) -> Dict[str, Dict[str, object]]:
        """Return the profiles in a manifest-friendly form."""
        manifest = {}
        for symbol, profile in self.profiles.items():
            manifest[symbol] = {
                "name": profile.name,
                "symbol": profile.symbol,
                "asset_class": profile.asset_class,
                "source": profile.source,
                "quote_currency": profile.quote_currency,
                "fee_percent_per_side": profile.fee_percent_per_side,
                "slippage_percent_per_side": profile.slippage_percent_per_side,
                "risk_percent_per_trade": profile.risk_percent_per_trade,
                "max_concurrent_open_risk_percent": profile.max_concurrent_open_risk_percent,
                "point_value": profile.point_value,
                "session_windows": [
                    {"start": window.start, "end": window.end, "timezone": window.timezone}
                    for window in profile.session_windows
                ],
                "session_name": profile.session_name,
            }
        return manifest


def _parse_clock(value: str) -> int:
    """Parse ``HH:MM`` into minutes of day."""
    hour, minute = value.split(":")
    return int(hour) * 60 + int(minute)


def load_instrument_profiles(path: str | None = None) -> InstrumentProfileSet:
    """Load and validate instrument profiles from a JSON file.

    The default path is package-relative so it works from both the repository
    and the backend container. Explicit relative paths remain project-root-relative.
    """
    if path is None:
        profile_path = Path(__file__).resolve().parents[1] / "config/instrument_profiles.json"
    else:
        profile_path = Path(path)
        if not profile_path.is_absolute():
            profile_path = Path(__file__).resolve().parents[3] / profile_path
    raw = json.loads(profile_path.read_text())
    # Support both bare dict {"BTCUSD": {...}} and wrapped {"profiles": {...}}.
    if "profiles" in raw and isinstance(raw["profiles"], dict):
        profiles_dict = raw["profiles"]
    else:
        profiles_dict = raw
    payload = InstrumentProfiles.model_validate({"profiles": profiles_dict})
    return InstrumentProfileSet(profiles=payload.profiles)
