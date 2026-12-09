from __future__ import annotations

def run_bootstrap_mc(trades: List[Dict[str, Any]], initial_equity: float = 10000.0,
                     n_simulations: int = 10000, seed: int = 42,
                     drawdown_limit_percent: Optional[float] = None) -> MonteCarloResult:
    """Bootstrap resample trades with replacement."""
    rng = np.random.default_rng(seed)
    pnls = np.array([t["net_pnl_usd"] for t in trades], dtype=float)
    n = len(pnls)
    if n == 0:
        return MonteCarloResult(n_simulations=0, seed=seed,
                                median_terminal_equity=initial_equity,
                                p05_terminal_equity=initial_equity,
                                p95_terminal_equity=initial_equity,
                                median_max_drawdown=0.0, p95_max_drawdown=0.0,
                                p95_losing_streak=0.0, prob_negative_terminal=0.0,
                                initial_equity=initial_equity, method="bootstrap")

    terminal_equities = np.empty(n_simulations)
    max_drawdowns = np.empty(n_simulations)
    losing_streaks = np.empty(n_simulations, dtype=int)

    for i in range(n_simulations):
        sample = rng.choice(pnls, size=n, replace=True)
        equity_curve = initial_equity + np.cumsum(sample)
        terminal_equities[i] = equity_curve[-1]
        max_drawdowns[i] = _max_drawdown(equity_curve)
        losing_streaks[i] = _longest_losing_streak(sample)

    prob_neg = float(np.mean(terminal_equities < initial_equity))
    prob_dd = 0.0
    if drawdown_limit_percent is not None:
        prob_dd = float(np.mean(max_drawdowns > drawdown_limit_percent))

    return MonteCarloResult(
        n_simulations=n_simulations, seed=seed,
        median_terminal_equity=float(np.median(terminal_equities)),
        p05_terminal_equity=float(np.percentile(terminal_equities, 5)),
        p95_terminal_equity=float(np.percentile(terminal_equities, 95)),
        median_max_drawdown=float(np.median(max_drawdowns)),
        p95_max_drawdown=float(np.percentile(max_drawdowns, 95)),
        p95_losing_streak=float(np.percentile(losing_streaks, 95)),
        prob_negative_terminal=prob_neg,
        prob_drawdown_limit_exceeded=prob_dd,
        initial_equity=initial_equity, method="bootstrap",
    )


def monte_carlo_to_dict(result: MonteCarloResult) -> Dict[str, Any]:
    return {
        "method": result.method,
        "n_simulations": result.n_simulations,
        "seed": result.seed,
        "initial_equity": result.initial_equity,
        "median_terminal_equity": round(result.median_terminal_equity, 4),
        "p05_terminal_equity": round(result.p05_terminal_equity, 4),
        "p95_terminal_equity": round(result.p95_terminal_equity, 4),
        "median_max_drawdown_pct": round(result.median_max_drawdown, 4),
        "p95_max_drawdown_pct": round(result.p95_max_drawdown, 4),
        "p95_losing_streak": result.p95_losing_streak,
        "prob_negative_terminal": round(result.prob_negative_terminal, 4),
        "prob_drawdown_limit_exceeded": round(result.prob_drawdown_limit_exceeded, 4),
    }

def run_trade_order_mc(trades: List[Dict[str, Any]], initial_equity: float = 10000.0,
                       n_simulations: int = 10000, seed: int = 42,
                       drawdown_limit_percent: Optional[float] = None) -> MonteCarloResult:
    """Reshuffle trade order to estimate drawdown and losing-streak distribution."""
    rng = np.random.default_rng(seed)
    pnls = np.array([t["net_pnl_usd"] for t in trades], dtype=float)
    n = len(pnls)
    if n == 0:
        return MonteCarloResult(n_simulations=0, seed=seed,
                                median_terminal_equity=initial_equity,
                                p05_terminal_equity=initial_equity,
                                p95_terminal_equity=initial_equity,
                                median_max_drawdown=0.0, p95_max_drawdown=0.0,
                                p95_losing_streak=0.0, prob_negative_terminal=0.0,
                                initial_equity=initial_equity, method="trade_order")

    terminal_equities = np.empty(n_simulations)
    max_drawdowns = np.empty(n_simulations)
    losing_streaks = np.empty(n_simulations, dtype=int)

    for i in range(n_simulations):
        perm = rng.permutation(n)
        shuffled = pnls[perm]
        equity_curve = initial_equity + np.cumsum(shuffled)
        terminal_equities[i] = equity_curve[-1]
        max_drawdowns[i] = _max_drawdown(equity_curve)
        losing_streaks[i] = _longest_losing_streak(shuffled)

    prob_neg = float(np.mean(terminal_equities < initial_equity))
    prob_dd = 0.0
    if drawdown_limit_percent is not None:
        prob_dd = float(np.mean(max_drawdowns > drawdown_limit_percent))

    return MonteCarloResult(
        n_simulations=n_simulations, seed=seed,
        median_terminal_equity=float(np.median(terminal_equities)),
        p05_terminal_equity=float(np.percentile(terminal_equities, 5)),
        p95_terminal_equity=float(np.percentile(terminal_equities, 95)),
        median_max_drawdown=float(np.median(max_drawdowns)),
        p95_max_drawdown=float(np.percentile(max_drawdowns, 95)),
        p95_losing_streak=float(np.percentile(losing_streaks, 95)),
        prob_negative_terminal=prob_neg,
        prob_drawdown_limit_exceeded=prob_dd,
        initial_equity=initial_equity, method="trade_order",
    )

"""
Monte Carlo validation for FLOW research strategies.

Two methods:
  A. Trade-order reshuffling: same trades, randomised order.
  B. Bootstrap resampling: sample trades with replacement.

Uses a deterministic random seed for reproducibility.
"""
import numpy as np
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class MonteCarloResult:
    n_simulations: int
    seed: int
    median_terminal_equity: float
    p05_terminal_equity: float
    p95_terminal_equity: float
    median_max_drawdown: float
    p95_max_drawdown: float
    p95_losing_streak: float
    prob_negative_terminal: float
    prob_drawdown_limit_exceeded: float = 0.0
    initial_equity: float = 0.0
    method: str = "trade_order"


def _max_drawdown(equity_curve: np.ndarray) -> float:
    if len(equity_curve) == 0:
        return 0.0
    peak = np.maximum.accumulate(equity_curve)
    drawdown = (peak - equity_curve) / np.where(peak > 0, peak, 1.0)
    return float(np.max(drawdown) * 100.0)


def _longest_losing_streak(pnls: np.ndarray) -> int:
    streak = max_streak = 0
    for pnl in pnls:
        if pnl < 0:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
    return max_streak
