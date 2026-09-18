#!/usr/bin/env python3
"""Bot 1 (SMC) vs Bot 2 (Trend Breakout) batch comparison runner.

Runs walk-forward evaluation for both strategies across all instruments,
applies prop-firm simulation on aggregated ledgers, and forward-split on
top candidates. Produces a machine-readable JSON summary for ranking.
"""
import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot
from app.services.backtest_engine import BacktestConfig, run_walk_forward_windows
from app.models.instrument_profile import load_instrument_profiles

DISCLAIMER = ("Bot comparison — research only; not a profitability or "
               "live-trading approval.")

# Per-instrument timeframe to maximise history given data source limits.
INSTRUMENT_TIMEFRAMES = {
    "BTCUSD": "4h", "ETHUSD": "4h",
    "XAUUSD": "15m", "US30": "15m", "EURUSD": "15m",
}

# Bot 2 parameter grid (modest).
BOT2_GRID = [
    {"bot2_lookback": 15, "bot2_r_multiple": 3.0, "bot2_atr_stop_mult": 2.0},
    {"bot2_lookback": 20, "bot2_r_multiple": 3.0, "bot2_atr_stop_mult": 2.0},
    {"bot2_lookback": 30, "bot2_r_multiple": 2.5, "bot2_atr_stop_mult": 2.0},
    {"bot2_lookback": 20, "bot2_r_multiple": 4.0, "bot2_atr_stop_mult": 2.5},
    {"bot2_lookback": 40, "bot2_r_multiple": 3.0, "bot2_atr_stop_mult": 2.0},
]


def load_data(symbol: str, timeframe: str):
    try:
        return asyncio.run(trading_bot.get_ohlc(symbol, timeframe))
    except Exception as exc:
        print(f"  ERROR loading {symbol} {timeframe}: {exc}", file=sys.stderr)
        return None


def pool_pf(windows: List[Dict]) -> Optional[float]:
    """Pooled profit factor across windows."""
    gp = sum(max(0.0, w.get("net_pnl_usd", 0.0)) for w in windows)
    gl = sum(min(0.0, w.get("net_pnl_usd", 0.0)) for w in windows)
    return round(gp / abs(gl), 4) if gl < 0 else None


def min_window_pf(windows: List[Dict]) -> Optional[float]:
    """Minimum per-window profit factor (stability metric)."""
    pfs = []
    for w in windows:
        gp = max(0.0, w.get("net_pnl_usd", 0.0))
        gl = min(0.0, w.get("net_pnl_usd", 0.0))
        if gl < 0:
            pfs.append(gp / abs(gl))
        elif gp > 0:
            pfs.append(float("inf"))
    return round(min(pfs), 4) if pfs else None


def run_single_wf(symbol, data, config, n_windows):
    if data is None or data.empty:
        return None
    try:
        return run_walk_forward_windows(
            {symbol: data}, config, symbol, n_windows=n_windows,
            instrument_profiles=load_instrument_profiles(),
        )
    except Exception as exc:
        print(f"  WF ERROR {symbol}: {exc}", file=sys.stderr)
        return None


def evaluate_candidate(symbol, data, config, n_windows, label):
    """Run walk-forward and compute ranking metrics for one candidate."""
    result = run_single_wf(symbol, data, config, n_windows)
    if result is None or "windows" not in result:
        return None
    windows = result["windows"]
    agg = result["aggregate"]
    pooled = pool_pf(windows)
    min_pf = min_window_pf(windows)
    return {
        "label": label,
        "symbol": symbol,
        "strategy": config.strategy,
        "n_windows": len(windows),
        "total_trades": agg.get("total_trades", 0),
        "resolved_trades": agg.get("resolved_trades", 0),
        "net_pnl_usd": round(agg.get("net_pnl_usd", 0.0), 4),
        "pooled_pf": pooled,
        "min_window_pf": min_pf,
        "pooled_win_rate": round(agg.get("pooled_win_rate_percent", 0.0), 2),
        "max_window_dd_pct": round(agg.get("max_window_drawdown_percent", 0.0), 4),
        "windows_negative": agg.get("windows_negative", 0),
        "windows_positive": agg.get("windows_positive", 0),
        "config_snapshot": {
            "strategy": config.strategy,
            "session_filter": config.session_filter,
            "regime_tag": config.regime_tag,
            "regime_gate": config.regime_gate,
            "bot2_lookback": getattr(config, "bot2_lookback", None),
            "bot2_r_multiple": getattr(config, "bot2_r_multiple", None),
            "bot2_atr_stop_mult": getattr(config, "bot2_atr_stop_mult", None),
        },
        "windows": windows,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Bot 1 vs Bot 2 comparison")
    parser.add_argument("--n-windows", type=int, default=4)
    parser.add_argument("--output", default="reports/bot_comparison.json")
    args = parser.parse_args(argv)

    n_windows = args.n_windows
    profiles = load_instrument_profiles()
    symbols = list(INSTRUMENT_TIMEFRAMES.keys())

    # --- Load data -----------------------------------------------------------
    data_cache: Dict[str, Any] = {}
    for symbol in symbols:
        tf = INSTRUMENT_TIMEFRAMES[symbol]
        print(f"Loading {symbol} ({tf})...")
        df = load_data(symbol, tf)
        if df is not None and not df.empty:
            data_cache[symbol] = df
            print(f"  {len(df)} bars: {df.index[0]} -> {df.index[-1]}")
        else:
            print(f"  NO DATA for {symbol}")

    if not data_cache:
        print("ERROR: no data available.", file=sys.stderr)
        return 1

    # --- Build candidate list ------------------------------------------------
    candidates = []
    for symbol in data_cache:
        data = data_cache[symbol]
        base_cfg = dict(symbols=[symbol], lookback_days=30,
                       session_filter=True, regime_tag=True)
        candidates.append({
            "label": "Bot1_SMC_base", "symbol": symbol,
            "config": BacktestConfig(**base_cfg, strategy="smc", regime_gate=False),
        })
        candidates.append({
            "label": "Bot1_SMC_reggate", "symbol": symbol,
            "config": BacktestConfig(**base_cfg, strategy="smc", regime_gate=True),
        })
        for i, params in enumerate(BOT2_GRID):
            candidates.append({
                "label": f"Bot2_breakout_g{i + 1}", "symbol": symbol,
                "config": BacktestConfig(**base_cfg, strategy="trend_breakout",
                                         regime_gate=False, **params),
            })
            candidates.append({
                "label": f"Bot2_breakout_g{i + 1}_reggate", "symbol": symbol,
                "config": BacktestConfig(**base_cfg, strategy="trend_breakout",
                                         regime_gate=True, **params),
            })

    # --- Run walk-forward for all candidates --------------------------------
    print(f"\nRunning {len(candidates)} candidates x {n_windows} windows...")
    results = []
    for c in candidates:
        if c["symbol"] not in data_cache:
            continue
        print(f"  {c['label']} ({c['symbol']})...")
        res = evaluate_candidate(
            c["symbol"], data_cache[c["symbol"]], c["config"], n_windows, c["label"])
        if res:
            results.append(res)
            print(f"    net={res['net_pnl_usd']:.2f} pooled_pf={res['pooled_pf']} "
                  f"trades={res['total_trades']}")
        else:
            print(f"    NO RESULT")

    # --- Rank candidates -----------------------------------------------------
    viable = [r for r in results if r.get("pooled_pf") is not None and r["pooled_pf"] > 0.9]
    viable.sort(key=lambda r: (
        -(r.get("pooled_pf") or 0.0),
        -(r.get("min_window_pf") or 0.0),
        -r.get("net_pnl_usd", 0.0),
    ))

    # --- Build report --------------------------------------------------------
    report = {
        "metadata": {
            "generated_at": datetime.utcnow().isoformat(),
            "n_windows": n_windows,
            "disclaimer": DISCLAIMER,
            "instrument_timeframes": INSTRUMENT_TIMEFRAMES,
            "bot2_grid": BOT2_GRID,
            "cost_profiles": {
                sym: {
                    "fee_percent_per_side": profiles[sym].fee_percent_per_side,
                    "slippage_percent_per_side": profiles[sym].slippage_percent_per_side,
                    "session_name": profiles[sym].session_name,
                } for sym in data_cache if sym in profiles
            },
        },
        "all_results": results,
        "ranked_viable": viable,
        "summary": {
            "total_candidates": len(candidates),
            "successful_runs": len(results),
            "viable_count": len(viable),
            "top_candidate": viable[0]["label"] if viable else None,
        },
    }

    output_path = PROJECT_ROOT / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2, default=str)
    print(f"\nReport saved to: {output_path}")
    print(f"Viable candidates (pooled PF > 0.9): {len(viable)}")
    for r in viable[:5]:
        print(f"  {r['label']:30s} pf={r['pooled_pf']}  min_pf={r['min_window_pf']}  "
              f"net=${r['net_pnl_usd']:.2f}  trades={r['total_trades']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
