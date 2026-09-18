"""Stage 2 "no-edge" sanity checks.

Runs the REAL SMC strategy (no candidate mocking) on deterministic,
zero-drift GBM paths. On a driftless random walk with the strategy's 4:1
payoff geometry (TP +2% / SL -0.5%) the theoretical win rate is ~20% and
gross expectancy is ~0; after per-side fees and slippage expectancy must be
negative. These tests assert the engine does not manufacture alpha from
noise (no look-ahead, no structural long bias, costs applied adversely).

Scope caveat: passing this shows absence of structural edge on RANDOM data;
it cannot prove the strategy lacks edge on real markets, and a finite set of
deterministic paths is a sample, not a proof.
"""
import numpy as np
import pandas as pd

from app.services.backtest_engine import BacktestConfig, run_backtest

SEEDS = (42, 7, 123)
INITIAL_CAPITAL = 10000.0


def gbm_frame(n=5000, seed=42, s0=100.0, sigma=0.003, wick=0.002):
    """Zero-drift GBM 15m OHLCV. Wicks are symmetric U(0, wick) on both sides
    so the candle-shape generator itself favours neither longs nor shorts."""
    rng = np.random.default_rng(seed)
    closes = s0 * np.exp(np.cumsum(rng.normal(0.0, sigma, n)))
    opens = np.empty(n)
    opens[0] = s0
    opens[1:] = closes[:-1]
    highs = np.maximum(opens, closes) * (1 + rng.uniform(0, 1, n) * wick)
    lows = np.minimum(opens, closes) * (1 - rng.uniform(0, 1, n) * wick)
    index = pd.date_range("2026-01-01", periods=n, freq="15min")
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows, "close": closes, "volume": 1.0},
        index=index,
    )


def run_gbm(seed):
    # run_backtest consumes in-memory frames directly; data fetching lives in
    # routers/scripts, so no engine refactor is needed for synthetic data.
    config = BacktestConfig(
        symbols=["BTCUSD"], lookback_days=30, initial_capital=INITIAL_CAPITAL
    )
    return run_backtest({"BTCUSD": gbm_frame(seed=seed)}, config)


def test_strategy_has_no_edge_on_random_data():
    summaries = [run_gbm(seed)["summary"] for seed in SEEDS]
    for summary in summaries:
        # The strategy must actually trade, otherwise this check is vacuous.
        assert summary["executed_trades"] >= 50
        # Win rate must not be implausibly high (theory ~20% for 4:1 payoff).
        assert summary["win_rate_percent"] < 55.0
        # After costs, expectancy must be around zero or negative; the small
        # positive tolerance (1% of capital) absorbs single-path noise.
        assert summary["net_pnl_usd"] <= INITIAL_CAPITAL * 0.01
    mean_gross = sum(s["gross_pnl_usd"] for s in summaries) / len(summaries)
    mean_net = sum(s["net_pnl_usd"] for s in summaries) / len(summaries)
    # Even BEFORE costs the mean gross expectancy is not positive on these
    # deterministic paths (observed: negative on every seed).
    assert mean_gross <= 0.0
    assert mean_net <= INITIAL_CAPITAL * 0.01
