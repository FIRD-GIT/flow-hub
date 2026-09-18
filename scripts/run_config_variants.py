#!/usr/bin/env python3
"""Config-variant experiments for US30 and XAUUSD (no engine changes).

Variants (each = 4-window walk-forward via run_walk_forward_windows):
  US30 RTH session      - session_filter=True (09:30-16:00 America/New_York), profile costs
  US30 CFD costs        - broker-calibrated costs (0.002% fee + 0.003% slip per side), no filter
  US30 RTH + CFD costs  - both
  XAU killzones         - session_filter=True (08-10, 13-15 UTC), profile costs
  XAU killzones + CFD   - killzones + broker-calibrated costs

Baselines (profile costs, no session filter) already exist in
reports/stage3_walk_forward_us30.json and reports/stage3_walk_forward.json.

Usage: python3 scripts/run_config_variants.py
"""
import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot  # noqa: E402
from app.services.backtest_engine import BacktestConfig, run_walk_forward_windows  # noqa: E402
from app.models.instrument_profile import load_instrument_profiles  # noqa: E402

# Broker-calibrated costs (retail CFD benchmarks):
#   US30: ~2-4 index points RT spread on ~52,500  -> ~0.01% RT  (0.005%/side)
#   XAU:  ~$0.35-0.70 RT on ~$3,500 gold          -> ~0.01-0.02% RT (0.005-0.01%/side)
# Profile defaults (0.08%/side US30, 0.15%/side XAU) are ~15-30x more
# conservative than these; both are reported for transparency.
CALIBRATED = {"fee_percent_per_side": 0.002, "slippage_percent_per_side": 0.003}


def calibrated_profiles(symbol: str):
    profiles = load_instrument_profiles()
    profile = profiles[symbol]
    updated = profile.model_copy(update={
        "fee_percent_per_side": CALIBRATED["fee_percent_per_side"],
        "slippage_percent_per_side": CALIBRATED["slippage_percent_per_side"],
    })
    return {symbol: updated}


def profile_dict(symbol: str):
    profiles = load_instrument_profiles()
    return {symbol: profiles[symbol]}


def summarize(name: str, result) -> dict:
    if "error" in result:
        print("  {}: ERROR {}".format(name, result["error"]))
        return {"error": result["error"]}
    agg = result.get("aggregate", {})
    print("  {:28s} net=${:>9.2f}  WR={:>5.1f}%  PF={:>5.3f}  trades={:>3}  maxDD={:>5.2f}%  fees=${:>8.2f}".format(
        name, agg.get("net_pnl_usd", 0.0), agg.get("pooled_win_rate_percent", 0.0),
        agg.get("profit_factor", 0.0) or 0.0, agg.get("total_trades", 0),
        agg.get("max_window_drawdown_percent", 0.0), agg.get("total_fees_usd", 0.0)))
    for w in result.get("windows", []):
        print("     W{}: net=${:>8.2f}  WR={:>5.1f}%  PF={:>5.2f}  trades={:>2}".format(
            w["window"], w["net_pnl_usd"], w["win_rate_percent"], w["profit_factor"] or 0.0, w["trades"]))
    return result


def main() -> int:
    data = {}
    for sym in ["US30", "XAUUSD"]:
        print("Loading {}...".format(sym))
        df = asyncio.run(trading_bot.get_ohlc(sym, "1h"))
        if df is None or df.empty:
            print("ERROR: no data for {}".format(sym))
            return 1
        data[sym] = df
        print("  {} bars: {} ({} -> {}), last close {:.2f}".format(
            sym, len(df), df.index[0], df.index[-1], df["close"].iloc[-1]))

    variants = [
        ("US30_rth_session", "US30", profile_dict("US30"), True, False),
        ("US30_cfd_costs", "US30", calibrated_profiles("US30"), False, False),
        ("US30_rth_cfd_costs", "US30", calibrated_profiles("US30"), True, False),
        ("US30_cfd_sweep", "US30", calibrated_profiles("US30"), False, True),
        ("XAU_killzones", "XAUUSD", profile_dict("XAUUSD"), True, False),
        ("XAU_killzones_cfd_costs", "XAUUSD", calibrated_profiles("XAUUSD"), True, False),
        ("XAU_killzones_cfd_sweep", "XAUUSD", calibrated_profiles("XAUUSD"), True, True),
    ]

    results = {}
    print("\n=== Variant walk-forwards (4 windows each) ===")
    for name, sym, profiles, session_filter, require_sweep in variants:
        config = BacktestConfig(symbols=[sym], lookback_days=730, timeframe="1h",
                                session_filter=session_filter,
                                require_liquidity_sweep=require_sweep)
        result = run_walk_forward_windows({sym: data[sym]}, config, sym,
                                          n_windows=4, instrument_profiles=profiles)
        results[name] = result
        summarize(name, result)

    output = {
        "metadata": {
            "purpose": "Config-variant comparison for US30/XAUUSD (session filter, calibrated costs)",
            "calibrated_costs_per_side": CALIBRATED,
            "disclaimer": "Historical simulation only; not investment advice or a profitability claim.",
        },
        "variants": results,
    }
    out_path = PROJECT_ROOT / "reports" / "config_variants_us30_xau.json"
    out_path.write_text(json.dumps(output, indent=2, default=str))
    print("\nSaved: {}".format(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
