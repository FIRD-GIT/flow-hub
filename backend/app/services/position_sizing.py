"""
Volatility- and stop-distance-adjusted position sizing for FLOW research.

Formula:
    position_size = (account_equity * risk_per_trade_percent)
                     / (stop_distance * point_value)

The implementation enforces instrument constraints (min/max lot, lot step)
and refuses to produce zero or invalid sizes.
"""
from dataclasses import dataclass
from math import floor, ceil
from typing import Optional, Tuple


@dataclass(frozen=True)
class SizingResult:
    size: float
    risk_amount: float
    rejected: bool
    rejection_reason: Optional[str] = None


@dataclass(frozen=True)
class PositionSizer:
    """Computes position sizes with instrument constraints."""
    point_value: float = 1.0
    min_lot: float = 0.01
    max_lot: float = 100.0
    lot_step: float = 0.01
    risk_per_trade_percent: float = 1.0  # e.g. 1.0 = 1% of equity
    fixed_unit_mode: bool = False        # dev mode: always size=1

    def size_trade(self, equity: float, stop_distance: float,
                   atr_value: Optional[float] = None) -> SizingResult:
        """Compute position size for a trade.

        Args:
            equity: current account equity.
            stop_distance: absolute stop distance in price points.
            atr_value: optional ATR for minimum-stop validation.
        """
        if self.fixed_unit_mode:
            return SizingResult(size=1.0, risk_amount=0.0, rejected=False)

        if equity <= 0:
            return SizingResult(0.0, 0.0, True, "invalid_equity")
        if stop_distance <= 0:
            return SizingResult(0.0, 0.0, True, "invalid_stop_distance")

        risk_amount = equity * self.risk_per_trade_percent / 100.0
        raw_size = risk_amount / (stop_distance * self.point_value)

        if raw_size <= 0:
            return SizingResult(0.0, 0.0, True, "zero_raw_size")

        # Round down to lot step
        rounded = floor(raw_size / self.lot_step) * self.lot_step
        rounded = round(rounded, 8)  # FP safety

        if rounded < self.min_lot:
            return SizingResult(0.0, 0.0, True, "below_min_lot")
        if rounded > self.max_lot:
            rounded = self.max_lot

        actual_risk = rounded * stop_distance * self.point_value
        return SizingResult(size=rounded, risk_amount=actual_risk, rejected=False)

    def validate_stop(self, stop_distance: float, atr_value: float,
                      min_atr_multiple: float = 0.5) -> Tuple[bool, Optional[str]]:
        """Ensure stop distance is not unreasonably tight relative to ATR."""
        if atr_value <= 0:
            return True, None  # cannot validate without ATR
        if stop_distance < atr_value * min_atr_multiple:
            return False, f"stop_tight_vs_atr ({stop_distance:.4f} < {min_atr_multiple}*ATR)"
        return True, None
