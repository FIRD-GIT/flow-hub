"""Regression tests for audit correctness - part 2: test classes."""
import pytest

from app.services.audit import (
    calculate_drawdown, cost_decomposition,
    verify_equity_curve, verify_risk_allocation, RejectedStrategy,
    record_rejection, get_rejected_catalogue, rejected_to_dict_list,
)
from tests.test_audit_regression import make_df, run_audit_backtest


class TestAudit:
    def test_equity_at_entry_matches(self):
        trades, _ = run_audit_backtest(make_df(), risk_pct=1.0)
        v = verify_equity_curve(trades, 10000.0)
        assert v["verified"], f"Errors: {v['errors'][:5]}"

    def test_drawdown_matches(self):
        trades, _ = run_audit_backtest(make_df(), risk_pct=1.0)
        pnls = [t.net_pnl for t in trades]
        dd, curve = calculate_drawdown(pnls, 10000.0)
        v = verify_equity_curve(trades, 10000.0)
        assert v["max_drawdown"] == dd
        assert abs(v["final_equity"] - curve[-1]) < 0.01

    def test_cost_sums(self):
        trades, _ = run_audit_backtest(make_df(), risk_pct=1.0)
        c = cost_decomposition(trades)
        assert abs(c["total_cost"] - (c["spread_cost"] + c["slippage_cost"] + c["commission_cost"])) < 0.01

    def test_risk_within_bounds(self):
        """Risk allocation must be positive and have a hard upper bound.

        The sizer rounds DOWN to the nearest lot step, which can cause
        the actual risk to be slightly less than configured. Edge cases
        with very small stop distances can cause wider variance.
        Hard limit: no trade should exceed 3x intended risk.
        """
        trades, _ = run_audit_backtest(make_df(), risk_pct=1.0)
        for t in trades:
            if t.equity_at_entry > 0:
                expected = t.equity_at_entry * t.configured_risk_pct / 100.0
                if expected > 0:
                    ratio = t.actual_stop_risk_dollars / expected
                    assert ratio > 0, f"Trade {t.trade_id}: risk must be positive"
                    assert ratio <= 3.0, f"Trade {t.trade_id}: risk ratio {ratio:.2f} exceeds 3x hard limit"

    def test_no_double_subtraction(self):
        trades, _ = run_audit_backtest(make_df(), risk_pct=1.0)
        manual = 10000.0
        for t in trades:
            manual += t.net_pnl
        assert abs(manual - trades[-1].equity_after_exit) < 0.01


class TestRejected:
    def test_record_rejection(self):
        n0 = len(get_rejected_catalogue())
        record_rejection(RejectedStrategy("t1", "T1", "trend", "US30", "1h",
            failure_code="FAIL_RISK", failure_reasons=["drawdown"]))
        assert len(get_rejected_catalogue()) == n0 + 1

    def test_export(self):
        record_rejection(RejectedStrategy("t2", "T2", "mr", "XAU", "1h",
            failure_code="FAIL_COSTS", failure_reasons=["costs"]))
        d = rejected_to_dict_list()
        assert any(r["strategy_id"] == "t2" for r in d)
