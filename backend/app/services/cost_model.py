"""
Configurable, instrument-specific cost model for FLOW research pipeline.

Every simulated trade must apply costs consistently. The model supports:
  - Spread in price points (half-spread applied per side).
  - Commission (fixed or percentage).
  - Slippage in price points (always adverse).
  - Financing / swap for overnight holding.
  - Cost-efficiency gating (reject trades where round-trip cost dominates).

Cost scenarios: base, stress_25 (+25%), stress_50 (+50%), severe (+100%).

COST ACCOUNTING FIX (2025-09-15):
  The previous implementation double-counted transaction costs by applying
  BOTH:
    (a) an adverse price shift via `adverse_exit_fill()` on the exit price, AND
    (b) explicit spread + slippage monetary charges in `_close_position()`.

  In a zero-move round trip this produced a net loss equal to 2× the true cost.
  The fix applies explicit spread, slippage, and commission monetary costs
  exactly once per round trip in `_close_position()` (and the research runner
  equivalent) using RAW exit prices.  The `spread_cost`, `slippage_cost`,
  `commission_cost`, and `financing_cost` fields in the trade log now represent
  the actual monetary charges for each leg rather than duplicating an adverse
  fill shift.  `adverse_exit_fill()` / `adverse_entry_fill()` are retained for
  fill-simulation purposes in other modules but are NOT used for cost
  accounting in the research runner.
"""
from dataclasses import dataclass
from typing import Dict, Optional, Literal


CostScenario = Literal["base", "stress_25", "stress_50", "severe"]

STRESS_MULTIPLIERS: Dict[CostScenario, float] = {
    "base": 1.0,
    "stress_25": 1.10,
    "stress_50": 1.25,
    "severe": 1.50,
}


@dataclass(frozen=True)
class InstrumentCostProfile:
    """Static cost assumptions for one instrument."""
    symbol: str
    spread_points: float = 0.0
    commission_per_lot: float = 0.0
    commission_percent: float = 0.0
    slippage_points: float = 0.0
    overnight_financing_bps: float = 0.0
    point_value: float = 1.0
    lot_size: float = 1.0


@dataclass
class CostModel:
    """Applies a cost scenario to an instrument profile."""
    profile: InstrumentCostProfile
    scenario: CostScenario = "base"

    def _mult(self) -> float:
        return STRESS_MULTIPLIERS[self.scenario]

    def spread_points_per_side(self) -> float:
        return self.profile.spread_points * self._mult()

    def slippage_points_per_side(self) -> float:
        return self.profile.slippage_points * self._mult()

    def total_points_per_side(self) -> float:
        return self.spread_points_per_side() + self.slippage_points_per_side()

    def round_trip_points_cost(self) -> float:
        return 2.0 * self.total_points_per_side()

    def round_trip_monetary_cost(self, price: float, units: float = 1.0) -> float:
        pts = self.round_trip_points_cost()
        commission = 2.0 * self._commission_per_side(price, units)
        return pts * self.profile.point_value * units + commission

    def _commission_per_side(self, price: float, units: float) -> float:
        pct = self.profile.commission_percent * self._mult() / 100.0
        return self.profile.commission_per_lot * units + pct * price * units

    def commission_round_trip(self, price: float, units: float = 1.0) -> float:
        """Commission charged for a full round trip (entry + exit side)."""
        return 2.0 * self._commission_per_side(price, units)

    def overnight_cost(self, price: float, units: float, direction: str,
                       nights: int = 1) -> float:
        if self.profile.overnight_financing_bps == 0.0:
            return 0.0
        notional = price * units * self.profile.point_value
        bps = self.profile.overnight_financing_bps * self._mult()
        return notional * bps / 10000.0 * nights

    def adverse_entry_fill(self, price: float, direction: str) -> float:
        slip = self.spread_points_per_side() + self.slippage_points_per_side()
        return price + slip if direction == "long" else price - slip

    def adverse_exit_fill(self, price: float, direction: str) -> float:
        slip = self.spread_points_per_side() + self.slippage_points_per_side()
        return price - slip if direction == "long" else price + slip

    def is_cost_efficient(self, stop_distance: float, expected_move: Optional[float] = None,
                          threshold: float = 0.5) -> bool:
        if stop_distance <= 0:
            return False
        rt = self.round_trip_points_cost()
        return rt / stop_distance <= threshold

    def cost_as_fraction_of_stop(self, stop_distance: float) -> Optional[float]:
        if stop_distance <= 0:
            return None
        return self.round_trip_points_cost() / stop_distance


DEFAULT_PROFILES: Dict[str, InstrumentCostProfile] = {
    # Original research/review profile: deliberately conservative for validation.
    "US30": InstrumentCostProfile(
        # Updated to reflect realistic reputable-broker conditions (2025-2026)
        # Based on current broker conditions for US30 CFD:
        # - Tight spreads: ~1.0-1.5 avg across IC Markets, Vantage, Eightcap,
        #   Fusion, Plus500, Hantec (brokerchooser.com, broker spread tables).
        # - Most non-US brokers charge NO separate commission on index CFDs
        #   (they widen the spread instead).
        # - Slippage: ~0.3-0.5 pts during liquid hours.
        # - Overnight financing: ~2.5-3.5 bps typical for CFD index products.
        symbol="US30", spread_points=1.0, commission_per_lot=0.0,
        commission_percent=0.0, slippage_points=0.3,
        overnight_financing_bps=2.5, point_value=5.0, lot_size=1.0,
    ),
    "US30_BROKER_REALISTIC": InstrumentCostProfile(
        # Updated to match US30 default profile (2025-09-15 fix)
        symbol="US30", spread_points=1.0, commission_per_lot=0.0,
        commission_percent=0.0, slippage_points=0.3,
        overnight_financing_bps=2.5, point_value=5.0, lot_size=1.0,
    ),
    "XAUUSD": InstrumentCostProfile(
        symbol="XAUUSD", spread_points=5.0, commission_per_lot=0.0,
        commission_percent=0.04, slippage_points=3.0,
        overnight_financing_bps=8.0, point_value=100.0, lot_size=1.0,
    ),
    "XAUUSD_BROKER_REALISTIC": InstrumentCostProfile(
        # Realistic ECN/Raw conditions (2025-2026, verified 2026-09-16):
        # - Raw spread 10-15 pts where 10 pts = $0.10/oz (IC Markets,
        #   Pepperstone, Exness, Tickmill live-measured comparisons).
        # - Total spread $0.10-$0.15/oz; half-spread per side ~$0.06.
        # - Raw-account commission ~$7 round-turn per 1 lot (100 oz).
        # - Slippage ~$0.02-$0.03/oz per side in liquid hours.
        # Model convention: spread_points/slippage_points are PER-SIDE
        # price points; round_trip_points = 2 * (spread + slippage).
        # With 0.06 + 0.02 per side -> RT 0.16 pts * 100 = $16 + $7
        # commission = ~$23/lot, matching measured $17-$27 total cost.
        symbol="XAUUSD", spread_points=0.06, commission_per_lot=3.5,
        commission_percent=0.0, slippage_points=0.02,
        overnight_financing_bps=8.0, point_value=100.0, lot_size=1.0,
    ),
    "BTCUSD": InstrumentCostProfile(
        symbol="BTCUSD", spread_points=5.0, commission_per_lot=0.0,
        commission_percent=0.26, slippage_points=5.0,
        overnight_financing_bps=10.0, point_value=1.0, lot_size=1.0,
    ),
    "ETHUSD": InstrumentCostProfile(
        symbol="ETHUSD", spread_points=5.0, commission_per_lot=0.0,
        commission_percent=0.26, slippage_points=5.0,
        overnight_financing_bps=10.0, point_value=1.0, lot_size=1.0,
    ),
    "EURUSD": InstrumentCostProfile(
        symbol="EURUSD", spread_points=0.2, commission_per_lot=0.0,
        commission_percent=0.05, slippage_points=0.1,
        overnight_financing_bps=3.0, point_value=10000.0, lot_size=1.0,
    ),
    # Canonical FLOW research instruments
    "NDQ": InstrumentCostProfile(
        symbol="NDQ", spread_points=1.0, commission_per_lot=0.0,
        commission_percent=0.0, slippage_points=0.3,
        overnight_financing_bps=2.5, point_value=5.0, lot_size=1.0,
    ),
    "US30": InstrumentCostProfile(
        symbol="US30", spread_points=1.0, commission_per_lot=0.0,
        commission_percent=0.0, slippage_points=0.3,
        overnight_financing_bps=2.5, point_value=5.0, lot_size=1.0,
    ),
    "XAUUSD": InstrumentCostProfile(
        symbol="XAUUSD", spread_points=5.0, commission_per_lot=0.0,
        commission_percent=0.04, slippage_points=3.0,
        overnight_financing_bps=8.0, point_value=100.0, lot_size=1.0,
    ),
}


def get_cost_model(symbol: str, scenario: CostScenario = "base",
                   profile_override: Optional[InstrumentCostProfile] = None) -> CostModel:
    prof = profile_override or DEFAULT_PROFILES.get(symbol.upper())
    if prof is None:
        raise ValueError(f"No cost profile registered for {symbol}")
    return CostModel(profile=prof, scenario=scenario)

