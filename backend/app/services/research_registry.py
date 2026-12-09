"""
Research strategy registry for FLOW Hub.

Every strategy has a unique identity with thesis metadata, versioning,
parameter tracking, data ranges, and approval status progression.

Status flow:
    draft -> smoke_tested -> development_tested -> walk_forward_tested
          -> holdout_tested -> paper_ready
    Any stage -> rejected | retired
"""
import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional, Tuple


StrategyStatus = Literal[
    "draft", "smoke_tested", "development_tested",
    "walk_forward_tested", "holdout_tested", "paper_ready",
    "rejected", "retired",
]

VALID_TRANSITIONS: Dict[StrategyStatus, set] = {
    "draft": {"smoke_tested", "rejected"},
    "smoke_tested": {"development_tested", "rejected"},
    "development_tested": {"walk_forward_tested", "rejected"},
    "walk_forward_tested": {"holdout_tested", "rejected"},
    "holdout_tested": {"paper_ready", "rejected"},
    "paper_ready": {"retired"},
    "rejected": set(),
    "retired": set(),
}


@dataclass
class StrategyEntry:
    strategy_id: str
    strategy_name: str
    version: str
    family: str
    instrument: str
    timeframe: str
    thesis: str
    parameters: Dict[str, Any]
    cost_scenario: str = "base"
    risk_profile: Dict[str, Any] = field(default_factory=dict)
    data_start: Optional[str] = None
    data_end: Optional[str] = None
    in_sample_range: Optional[Tuple[str, str]] = None
    validation_range: Optional[Tuple[str, str]] = None
    holdout_range: Optional[Tuple[str, str]] = None
    config_hash: Optional[str] = None
    status: StrategyStatus = "draft"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    notes: List[str] = field(default_factory=list)

    def compute_hash(self) -> str:
        """Deterministic hash of strategy identity + parameters."""
        payload = json.dumps({
            "family": self.family,
            "instrument": self.instrument,
            "timeframe": self.timeframe,
            "parameters": self.parameters,
        }, sort_keys=True, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()[:16]

    def can_transition_to(self, new_status: StrategyStatus) -> bool:
        return new_status in VALID_TRANSITIONS.get(self.status, set())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class StrategyRegistry:
    """In-memory registry of research strategies."""

    def __init__(self):
        self._entries: Dict[str, StrategyEntry] = {}

    def register(self, entry: StrategyEntry) -> str:
        """Register a strategy. Returns strategy_id."""
        entry.config_hash = entry.compute_hash()
        self._entries[str(entry.strategy_id)] = entry
        return entry.strategy_id

    def get(self, strategy_id: str) -> Optional[StrategyEntry]:
        return self._entries.get(strategy_id)

    def update_status(self, strategy_id: str, new_status: StrategyStatus,
                      note: Optional[str] = None) -> bool:
        entry = self._entries.get(strategy_id)
        if entry is None:
            return False
        if not entry.can_transition_to(new_status):
            return False
        entry.status = new_status
        if note:
            entry.notes.append(f"{datetime.now(timezone.utc).isoformat()}: {note}")
        return True

    def list_by_family(self, family: str) -> List[StrategyEntry]:
        return [e for e in self._entries.values() if e.family == family]

    def list_all(self) -> List[StrategyEntry]:
        return list(self._entries.values())

    def to_dict_list(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self._entries.values()]


# Global singleton registry
registry = StrategyRegistry()
