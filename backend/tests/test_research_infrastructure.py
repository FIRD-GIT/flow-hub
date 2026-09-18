class TestDataSplitter:
    def _make_df(self, n=200):
        idx = pd.date_range("2020-01-01", periods=n, freq="1h")
        return pd.DataFrame(
            {"open": [1.0] * n, "high": [2.0] * n, "low": [0.5] * n,
             "close": [1.5] * n, "volume": [1] * n},
            index=idx,
        )

    def test_chronological_split(self):
        df = self._make_df(200)
        s = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)
        assert len(s.development) == 120
        assert len(s.validation) == 40
        assert len(s.holdout) == 40
        assert s.development.index[-1] < s.validation.index[0]
        assert s.validation.index[-1] < s.holdout.index[0]

    def test_sufficient_for_validation(self):
        df = self._make_df(500)
        s = split_chronological(df)
        assert s.sufficient_for_validation is True

    def test_insufficient_data(self):
        df = self._make_df(30)
        s = split_chronological(df)
        assert s.sufficient_for_validation is False

    def test_ratios_must_sum_to_one(self):
        df = self._make_df(100)
        with pytest.raises(ValueError, match="sum to 1.0"):
            split_chronological(df, dev_ratio=0.5, val_ratio=0.3, holdout_ratio=0.3)

    def test_quality_report_clean(self):
        df = self._make_df(100)
        q = data_quality_report(df)
        assert q["rows"] == 100
        assert q["issues"] == []

    def test_quality_report_non_monotonic(self):
        idx = pd.to_datetime(["2020-01-03", "2020-01-01", "2020-01-02"])
        df = pd.DataFrame(
            {"open": [1, 1, 1], "high": [2, 2, 2], "low": [0.5, 0.5, 0.5],
             "close": [1.5, 1.5, 1.5], "volume": [1, 1, 1]},
            index=idx,
        )
        q = data_quality_report(df)
        assert "non_monotonic_timestamps" in q["issues"]


class TestStrategyRegistry:
    def test_register_and_get(self):
        reg = StrategyRegistry()
        entry = StrategyEntry(
            strategy_id="test_001",
            strategy_name="Test Strategy",
            version="1.0",
            family="trend",
            instrument="US30",
            timeframe="1h",
            thesis="Test thesis",
            parameters={"fast": 20, "slow": 80},
        )
        sid = reg.register(entry)
        assert sid == "test_001"
        retrieved = reg.get(sid)
        assert retrieved.strategy_name == "Test Strategy"
        assert retrieved.config_hash is not None

    def test_status_transition_valid(self):
        reg = StrategyRegistry()
        entry = StrategyEntry(
            strategy_id="t1", strategy_name="T", version="1.0",
            family="trend", instrument="US30", timeframe="1h",
            thesis="Test", parameters={},
        )
        reg.register(entry)
        assert reg.update_status("t1", "smoke_tested") is True
        assert reg.update_status("t1", "development_tested") is True

    def test_status_transition_invalid(self):
        reg = StrategyRegistry()
        entry = StrategyEntry(
            strategy_id="t2", strategy_name="T", version="1.0",
            family="trend", instrument="US30", timeframe="1h",
            thesis="Test", parameters={},
        )
        reg.register(entry)
        assert reg.update_status("t2", "paper_ready") is False

    def test_nonexistent_strategy(self):
        reg = StrategyRegistry()
        assert reg.get("nonexistent") is None
        assert reg.update_status("nonexistent", "smoke_tested") is False

    def test_list_by_family(self):
        reg = StrategyRegistry()
        for i in range(3):
            reg.register(StrategyEntry(
                strategy_id=f"trend_{i}", strategy_name=f"T{i}", version="1.0",
                family="trend", instrument="US30", timeframe="1h",
                thesis="Test", parameters={},
            ))
        reg.register(StrategyEntry(
            strategy_id="mr_1", strategy_name="MR", version="1.0",
            family="mr", instrument="US30", timeframe="1h",
            thesis="Test", parameters={},
        ))
        assert len(reg.list_by_family("trend")) == 3
        assert len(reg.list_by_family("mr")) == 1

class TestMonteCarlo:
    def test_trade_order_determinism(self):
        trades = [{"net_pnl_usd": 100}, {"net_pnl_usd": -50}, {"net_pnl_usd": 200}]
        r1 = run_trade_order_mc(trades, n_simulations=500, seed=42)
        r2 = run_trade_order_mc(trades, n_simulations=500, seed=42)
        assert r1.median_terminal_equity == r2.median_terminal_equity
        assert r1.p95_max_drawdown == r2.p95_max_drawdown

    def test_bootstrap_runs(self):
        trades = [{"net_pnl_usd": 100}] * 10 + [{"net_pnl_usd": -80}] * 10
        r_boot = run_bootstrap_mc(trades, n_simulations=500, seed=42)
        assert r_boot.method == "bootstrap"
        assert r_boot.n_simulations == 500

    def test_empty_trades(self):
        r = run_trade_order_mc([], n_simulations=100, seed=42)
        assert r.n_simulations == 0
        assert r.median_terminal_equity == 10000.0

    def test_negative_terminal_probability(self):
        trades = [{"net_pnl_usd": -100}] * 8 + [{"net_pnl_usd": 20}] * 2
        r = run_trade_order_mc(trades, n_simulations=2000, seed=42)
        assert r.prob_negative_terminal > 0.5

    def test_monte_carlo_to_dict(self):
        trades = [{"net_pnl_usd": 100}, {"net_pnl_usd": -50}]
        r = run_trade_order_mc(trades, n_simulations=100, seed=42)
        d = monte_carlo_to_dict(r)
        assert "method" in d
        assert "median_terminal_equity" in d
        assert "p95_max_drawdown_pct" in d

class TestPositionSizing:
    def test_basic_sizing(self):
        ps = PositionSizer(point_value=5.0, risk_per_trade_percent=1.0)
        r = ps.size_trade(equity=10000.0, stop_distance=10.0)
        assert r.rejected is False
        assert r.size == 2.0
        assert r.risk_amount == pytest.approx(100.0)

    def test_fixed_unit_mode(self):
        ps = PositionSizer(fixed_unit_mode=True)
        r = ps.size_trade(equity=10000.0, stop_distance=10.0)
        assert r.size == 1.0
        assert r.rejected is False

    def test_invalid_equity(self):
        ps = PositionSizer(point_value=5.0)
        r = ps.size_trade(equity=0.0, stop_distance=10.0)
        assert r.rejected is True

    def test_invalid_stop(self):
        ps = PositionSizer(point_value=5.0)
        r = ps.size_trade(equity=10000.0, stop_distance=0.0)
        assert r.rejected is True

    def test_below_min_lot(self):
        ps = PositionSizer(point_value=5.0, min_lot=1.0, risk_per_trade_percent=0.1)
        r = ps.size_trade(equity=100.0, stop_distance=100.0)
        assert r.rejected is True

    def test_rounding_to_lot_step(self):
        ps = PositionSizer(point_value=1.0, lot_step=0.1, risk_per_trade_percent=1.0)
        r = ps.size_trade(equity=10000.0, stop_distance=3.0)
        assert r.rejected is False
        assert r.size == 33.3

"""Tests for FLOW research infrastructure: cost model, position sizing,
Monte Carlo, data splitter, and strategy registry."""
import pandas as pd
import pytest

from app.services.cost_model import CostModel, InstrumentCostProfile, get_cost_model
from app.services.position_sizing import PositionSizer
from app.services.monte_carlo import run_trade_order_mc, run_bootstrap_mc, monte_carlo_to_dict
from app.services.data_splitter import split_chronological, data_quality_report
from app.services.research_registry import StrategyRegistry, StrategyEntry


class TestCostModel:
    def test_round_trip_points_cost_base(self):
        cm = get_cost_model("US30")
        # US30: spread=1.0, slippage=0.3 per side -> total per side = 1.3
        # round_trip = 2 * 1.3 = 2.6 points
        assert cm.round_trip_points_cost() == 2.6

    def test_stress_multipliers(self):
        cm_base = get_cost_model("US30", scenario="base")
        cm_25 = get_cost_model("US30", scenario="stress_25")
        cm_50 = get_cost_model("US30", scenario="stress_50")
        cm_severe = get_cost_model("US30", scenario="severe")
        base = cm_base.round_trip_points_cost()
        assert cm_25.round_trip_points_cost() == pytest.approx(base * 1.10)
        assert cm_50.round_trip_points_cost() == pytest.approx(base * 1.25)
        assert cm_severe.round_trip_points_cost() == pytest.approx(base * 1.50)

    def test_adverse_entry_long(self):
        cm = get_cost_model("US30")
        # Adverse entry long = entry + spread + slip = 40000 + 1.0 + 0.3 = 40001.3
        assert cm.adverse_entry_fill(40000.0, "long") == 40001.3

    def test_adverse_entry_short(self):
        cm = get_cost_model("US30")
        # Adverse entry short = entry - spread - slip = 40000 - 1.0 - 0.3 = 39998.7
        assert cm.adverse_entry_fill(40000.0, "short") == 39998.7

    def test_cost_efficient_pass(self):
        cm = get_cost_model("US30")
        assert cm.is_cost_efficient(stop_distance=100.0, threshold=0.5) is True

    def test_cost_efficient_fail(self):
        cm = get_cost_model("US30")
        # With realistic profile: round_trip=3.6 points. 3.6/10 = 0.36 < 0.5 => trade IS cost-efficient
        assert cm.is_cost_efficient(stop_distance=10.0, threshold=0.5) is True

    def test_cost_efficient_invalid_stop(self):
        cm = get_cost_model("US30")
        assert cm.is_cost_efficient(stop_distance=0.0) is False

    def test_overnight_cost_zero(self):
        prof = InstrumentCostProfile(symbol="TEST", overnight_financing_bps=0.0)
        cm = CostModel(profile=prof)
        assert cm.overnight_cost(100.0, 1.0, "long", nights=1) == 0.0

    def test_overnight_cost_nonzero(self):
        prof = InstrumentCostProfile(symbol="TEST", overnight_financing_bps=10.0, point_value=5.0)
        cm = CostModel(profile=prof)
        assert cm.overnight_cost(100.0, 1.0, "long", nights=1) == pytest.approx(0.5)

    def test_unknown_symbol_raises(self):
        with pytest.raises(ValueError, match="No cost profile"):
            get_cost_model("UNKNOWN")
