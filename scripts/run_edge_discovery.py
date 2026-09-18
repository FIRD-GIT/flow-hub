#!/usr/bin/env python3
"""FLOW Edge Discovery Programme — full cycle runner (Part 1/4: imports + helpers + grids)."""
import csv, json, os, sys
from datetime import datetime
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.services.backtest_engine import BacktestConfig, run_backtest, run_walk_forward_windows
from app.services.strategy_data import prepare_data
from app.models.instrument_profile import load_instrument_profiles

REPORT_DIR = PROJECT_ROOT / "reports"
REPORT_DIR.mkdir(exist_ok=True)
INSTRUMENT_PROFILES = load_instrument_profiles()

COST_OVERRIDES = {
    "US30": {"fee": 0.02, "slippage": 0.02},
    "XAUUSD": {"fee": 0.04, "slippage": 0.03},
    "BTCUSD": {"fee": 0.26, "slippage": 0.05},
    "ETHUSD": {"fee": 0.26, "slippage": 0.05},
}

US30_CSV = PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv"


def load_us30():
    df = pd.read_csv(US30_CSV, index_col=0, parse_dates=True)
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna()


def load_xau(timeframe="1h"):
    from app.services.hf_data_loader import load_hf_ohlc
    return load_hf_ohlc("XAUUSD", timeframe)


def load_btc_eth():
    # BTC/ETH extended history unavailable: Kraken API caps at 721 bars per
    # request (~30 days on 1h), which is insufficient for walk-forward
    # validation. Per the no-data-fabrication guardrail, crypto is marked
    # unavailable rather than tested on a short unvalidated sample.
    return {}


def make_config(symbol, strategy, strategy_params=None, costs=None, lookback_days=36500):
    c = costs or COST_OVERRIDES.get(symbol, {"fee": 0.05, "slippage": 0.05})
    kwargs = dict(symbols=[symbol], strategy=strategy, lookback_days=lookback_days,
                  fee_percent_per_side=c["fee"], slippage_percent_per_side=c["slippage"], regime_tag=True)
    if strategy_params:
        kwargs.update(strategy_params)
    return BacktestConfig(**kwargs)


def run_backtest_prepared(data, config):
    prepared = {sym: prepare_data(df, config.strategy, config) for sym, df in data.items()}
    return run_backtest(prepared, config)


def _pf(result):
    trades = result.get("trades", [])
    gp = sum(t["net_pnl_usd"] for t in trades if t["net_pnl_usd"] > 0)
    gl = abs(sum(t["net_pnl_usd"] for t in trades if t["net_pnl_usd"] < 0))
    return round(gp / gl, 3) if gl > 0 else None


def extract_metrics(result):
    s = result["summary"]
    return {
        "trades": s["executed_trades"], "won": s["won_trades"], "lost": s["lost_trades"],
        "net_pnl": round(s["net_pnl_usd"], 2), "gross_pnl": round(s["gross_pnl_usd"], 2),
        "fees": round(s["total_fees_usd"], 2), "win_rate": round(s["win_rate_percent"], 1),
        "max_dd": round(s["maximum_drawdown_percent"], 2), "profit_factor": _pf(result),
        "expectancy": round(s["net_pnl_usd"] / max(s["executed_trades"], 1), 2),
    }


HTF_GRID = [
    {"htf_ema_period": 30, "pullback_ema_period": 15, "atr_stop_mult": 2.0, "r_multiple": 2.5, "pullback_buffer": 0.002},
    {"htf_ema_period": 50, "pullback_ema_period": 20, "atr_stop_mult": 2.5, "r_multiple": 3.0, "pullback_buffer": 0.002},
    {"htf_ema_period": 50, "pullback_ema_period": 20, "atr_stop_mult": 2.0, "r_multiple": 2.5, "pullback_buffer": 0.003},
    {"htf_ema_period": 100, "pullback_ema_period": 30, "atr_stop_mult": 3.0, "r_multiple": 3.0, "pullback_buffer": 0.002},
]
ORB_GRID = [
    {"orb_minutes": 60, "orb_session_start_utc": "14:30", "atr_stop_mult": 2.0, "r_multiple": 2.5},
    {"orb_minutes": 120, "orb_session_start_utc": "14:30", "atr_stop_mult": 2.0, "r_multiple": 2.5},
    {"orb_minutes": 60, "orb_session_start_utc": "13:00", "atr_stop_mult": 2.5, "r_multiple": 3.0},
    {"orb_minutes": 60, "orb_session_start_utc": "08:00", "atr_stop_mult": 2.0, "r_multiple": 2.5},
]
VOL_GRID = [
    {"mom_period": 10, "vol_pct_low": 20, "vol_pct_high": 80, "atr_stop_mult": 2.0, "r_multiple": 2.5},
    {"mom_period": 20, "vol_pct_low": 20, "vol_pct_high": 80, "atr_stop_mult": 2.0, "r_multiple": 2.5},
    {"mom_period": 10, "vol_pct_low": 30, "vol_pct_high": 70, "atr_stop_mult": 2.5, "r_multiple": 3.0},
]
MR_GRID = [
    {"rsi_period": 14, "rsi_oversold": 30, "rsi_overbought": 70, "chop_threshold": 0.25, "atr_stop_mult": 2.0, "mr_target_mult": 1.5},
    {"rsi_period": 14, "rsi_oversold": 25, "rsi_overbought": 75, "chop_threshold": 0.25, "atr_stop_mult": 2.0, "mr_target_mult": 1.5},
    {"rsi_period": 14, "rsi_oversold": 30, "rsi_overbought": 70, "chop_threshold": 0.35, "atr_stop_mult": 2.5, "mr_target_mult": 2.0},
]
STRATEGY_GRIDS = {"htf_trend": HTF_GRID, "orb": ORB_GRID, "vol_momentum": VOL_GRID, "mr_regime": MR_GRID}


def cycle_5(symbol, data, strategy, costs):
    results = []
    if data is None or (hasattr(data, "empty") and data.empty):
        return results
    for i, params in enumerate(STRATEGY_GRIDS.get(strategy, [])):
        cfg = make_config(symbol, strategy, params, costs)
        split_idx = int(len(data) * 0.85)
        try:
            result = run_backtest_prepared({symbol: data.iloc[:split_idx]}, cfg)
            m = extract_metrics(result)
            m.update({"symbol": symbol, "strategy": strategy, "config_id": i + 1, "params": params, "dev_bars": split_idx})
            results.append(m)
        except Exception as e:
            results.append({"symbol": symbol, "strategy": strategy, "config_id": i + 1, "error": str(e)})
    return results


def cycle_6(symbol, data, strategy, costs, params, n_windows=12):
    if data is None or (hasattr(data, "empty") and data.empty):
        return None
    split_idx = int(len(data) * 0.85)
    dev_data = data.iloc[:split_idx]
    cfg = make_config(symbol, strategy, params, costs, lookback_days=36500)
    try:
        return run_walk_forward_windows({symbol: dev_data}, cfg, symbol, n_windows=n_windows)
    except Exception as e:
        return {"error": str(e)}


def walk_forward_summary(result):
    if result is None or "error" in result:
        return result
    agg = result.get("aggregate", {})
    windows = result.get("windows", [])
    pnls = [w["net_pnl_usd"] for w in windows]
    pfs = [w.get("profit_factor") for w in windows if w.get("profit_factor") is not None]
    return {
        "n_windows": len(windows), "pooled_pf": agg.get("profit_factor"),
        "pooled_net_pnl": round(agg.get("net_pnl_usd", 0), 2),
        "pooled_win_rate": agg.get("pooled_win_rate_percent"),
        "pooled_trades": agg.get("total_trades"),
        "min_window_pf": round(min(pfs), 3) if pfs else None,
        "max_window_pf": round(max(pfs), 3) if pfs else None,
        "pct_positive_windows": round(agg.get("windows_positive", 0) / max(len(windows), 1) * 100, 1),
        "worst_window_pnl": round(min(pnls), 2) if pnls else None,
        "best_window_pnl": round(max(pnls), 2) if pnls else None,
        "max_dd": agg.get("max_window_drawdown_percent"),
        "mean_dd": agg.get("mean_window_drawdown_percent"),
    }


def cycle_7_cost_stress(symbol, data, strategy, costs, params):
    if data is None or (hasattr(data, "empty") and data.empty):
        return []
    split_idx = int(len(data) * 0.85)
    dev_data = data.iloc[:split_idx]
    results = []
    for mult in [1.0, 1.25, 1.50]:
        stressed = {"fee": costs["fee"] * mult, "slippage": costs["slippage"] * mult}
        cfg = make_config(symbol, strategy, params, stressed)
        try:
            result = run_backtest_prepared({symbol: dev_data}, cfg)
            m = extract_metrics(result)
            m["cost_multiplier"] = mult
            results.append(m)
        except Exception as e:
            results.append({"cost_multiplier": mult, "error": str(e)})
    return results


def cycle_8_prop_firm(symbol, data, strategy, costs, params):
    if data is None or (hasattr(data, "empty") and data.empty):
        return None
    split_idx = int(len(data) * 0.85)
    dev_data = data.iloc[:split_idx]
    cfg = make_config(symbol, strategy, params, costs)
    try:
        result = run_backtest_prepared({symbol: dev_data}, cfg)
    except Exception as e:
        return {"error": str(e)}
    DAILY_LOSS_LIMIT_PCT = 5.0
    MAX_DD_PCT = 10.0
    MIN_TRADING_DAYS = 5
    INITIAL_CAPITAL = result["summary"]["initial_capital"]
    trades = result.get("trades", [])
    daily_pnl = {}
    for t in trades:
        ts = t.get("signal_timestamp") or t.get("entry_timestamp")
        if ts is None:
            continue
        day = pd.Timestamp(ts).date()
        daily_pnl[day] = daily_pnl.get(day, 0) + t["net_pnl_usd"]
    violations = []
    max_daily_loss = 0
    for day, pnl in sorted(daily_pnl.items()):
        daily_pct = (pnl / INITIAL_CAPITAL) * 100
        max_daily_loss = min(max_daily_loss, daily_pct)
        if daily_pct < -DAILY_LOSS_LIMIT_PCT:
            violations.append(f"daily_loss_violation_{day}")
    max_dd = result["summary"]["maximum_drawdown_percent"]
    dd_violation = max_dd > MAX_DD_PCT
    n_trading_days = len(daily_pnl)
    min_days_ok = n_trading_days >= MIN_TRADING_DAYS
    return {
        "compliant": len(violations) == 0 and not dd_violation and min_days_ok,
        "total_pnl": round(result["summary"]["net_pnl_usd"], 2),
        "max_daily_loss_pct": round(max_daily_loss, 2),
        "max_drawdown_pct": round(max_dd, 2),
        "n_trading_days": n_trading_days,
        "daily_loss_violations": violations,
        "dd_violation": dd_violation,
        "min_days_met": min_days_ok,
        "result_positive": result["summary"]["net_pnl_usd"] > 0,
    }


def cycle_9_holdout(symbol, data, strategy, costs, params):
    if data is None or (hasattr(data, "empty") and data.empty):
        return None
    split_idx = int(len(data) * 0.85)
    holdout_data = data.iloc[split_idx:]
    cfg = make_config(symbol, strategy, params, costs)
    try:
        result = run_backtest_prepared({symbol: holdout_data}, cfg)
        m = extract_metrics(result)
        m["holdout_bars"] = len(holdout_data)
        m["holdout_start"] = str(holdout_data.index[0])
        m["holdout_end"] = str(holdout_data.index[-1])
        return m
    except Exception as e:
        return {"error": str(e)}


def main():
    run_id = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    print(f"=== FLOW Edge Discovery Programme - run {run_id} ===\n")

    print("Loading data...")
    us30_data = load_us30()
    xau_1h = load_xau("1h")
    xau_15m = load_xau("15m")
    crypto_data = load_btc_eth()

    print(f"  US30: {len(us30_data)} bars, {us30_data.index[0]} -> {us30_data.index[-1]}")
    print(f"  XAU 1h: {len(xau_1h)} bars, {xau_1h.index[0]} -> {xau_1h.index[-1]}")
    print(f"  XAU 15m: {len(xau_15m)} bars, {xau_15m.index[0]} -> {xau_15m.index[-1]}")
    for sym, df in crypto_data.items():
        print(f"  {sym}: {len(df)} bars")

    test_matrix = [
        ("US30", us30_data, "1h", COST_OVERRIDES["US30"]),
        ("XAUUSD", xau_1h, "1h", COST_OVERRIDES["XAUUSD"]),
        ("XAUUSD", xau_15m, "15m", COST_OVERRIDES["XAUUSD"]),
    ]
    for sym in ["BTCUSD", "ETHUSD"]:
        if sym in crypto_data:
            test_matrix.append((sym, crypto_data[sym], "1h", COST_OVERRIDES[sym]))

    strategies = ["htf_trend", "orb", "vol_momentum", "mr_regime"]

    # Cycle 0: Data Audit
    print("\n--- Cycle 0: Data Audit ---")
    audit = {"run_id": run_id, "timestamp": datetime.utcnow().isoformat(), "instruments": {},
             "engine": {"strategy_families": strategies, "shared_cost_model": True,
                        "session_filter": True, "regime_tag": True,
                        "walk_forward_runner": "run_walk_forward_windows"},
             "guardrails": {"manual_signal_only": True, "no_data_fabrication": True,
                            "no_holdout_contamination": True, "no_premature_complexity": True}}
    for sym, data, tf, costs in test_matrix:
        key = f"{sym}_{tf}"
        audit["instruments"][key] = {"symbol": sym, "timeframe": tf, "bars": len(data),
                                      "start": str(data.index[0]), "end": str(data.index[-1]),
                                      "costs": costs,
                                      "source": "dukascopy_proxy" if sym == "US30" else (
                                          "hf_cache" if sym == "XAUUSD" else "kraken_api"),
                                      "is_proxy": sym in ("US30", "XAUUSD")}
    with open(REPORT_DIR / "flow_edge_data_manifest.json", "w") as f:
        json.dump(audit, f, indent=2, default=str)
    print(f"  Wrote data manifest: {len(test_matrix)} instrument/timeframe combos")

    # Cycle 5: Exploratory Development Tests
    print("\n--- Cycle 5: Exploratory Development Tests ---")
    all_exploration = []
    for sym, data, tf, costs in test_matrix:
        for strat in strategies:
            print(f"  {sym}/{tf}/{strat}...")
            results = cycle_5(sym, data, strat, costs)
            for r in results:
                r["timeframe"] = tf
            all_exploration.extend(results)

    with open(REPORT_DIR / "flow_edge_cycle_5_exploration.json", "w") as f:
        json.dump(all_exploration, f, indent=2, default=str)

    csv_path = REPORT_DIR / "flow_edge_cycle_5_exploration.csv"
    if all_exploration:
        flat = []
        for r in all_exploration:
            row = {k: v for k, v in r.items() if k != "params"}
            if "params" in r and isinstance(r["params"], dict):
                for pk, pv in r["params"].items():
                    row[f"param_{pk}"] = pv
            flat.append(row)
        with open(csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=flat[0].keys())
            writer.writeheader()
            writer.writerows(flat)
    print(f"  Wrote {len(all_exploration)} exploration results")

    # Cycle 6: Walk-Forward Validation
    print("\n--- Cycle 6: Walk-Forward Validation ---")
    all_walkforward = {}
    for sym, data, tf, costs in test_matrix:
        if data is None or len(data) < 100:
            continue
        n_windows = min(12, max(3, len(data) // 500))
        for strat in strategies:
            strat_results = [r for r in all_exploration
                            if r.get("symbol") == sym and r.get("strategy") == strat
                            and r.get("timeframe") == tf and "error" not in r]
            if not strat_results:
                continue
            best = max(strat_results, key=lambda x: x.get("net_pnl", -99999))
            best_params = best.get("params", {})
            print(f"  {sym}/{tf}/{strat} (windows={n_windows})...")
            wf_result = cycle_6(sym, data, strat, costs, best_params, n_windows)
            wf_summary = walk_forward_summary(wf_result)
            all_walkforward[f"{sym}_{tf}_{strat}"] = {
                "symbol": sym, "timeframe": tf, "strategy": strat,
                "selected_params": best_params, "walk_forward": wf_summary, "raw_result": wf_result}
    with open(REPORT_DIR / "flow_edge_cycle_6_walkforward.json", "w") as f:
        json.dump(all_walkforward, f, indent=2, default=str)
    print(f"  Wrote {len(all_walkforward)} walk-forward results")

    # Cycle 7: Cost Stress
    print("\n--- Cycle 7: Cost Stress ---")
    all_stress = {}
    for sym, data, tf, costs in test_matrix:
        if data is None or len(data) < 100:
            continue
        for strat in strategies:
            strat_results = [r for r in all_exploration
                            if r.get("symbol") == sym and r.get("strategy") == strat
                            and r.get("timeframe") == tf and "error" not in r]
            if not strat_results:
                continue
            best = max(strat_results, key=lambda x: x.get("net_pnl", -99999))
            stress_results = cycle_7_cost_stress(sym, data, strat, costs, best.get("params", {}))
            all_stress[f"{sym}_{tf}_{strat}"] = {
                "symbol": sym, "timeframe": tf, "strategy": strat, "cost_stress": stress_results}
    with open(REPORT_DIR / "flow_edge_cycle_7_robustness.json", "w") as f:
        json.dump(all_stress, f, indent=2, default=str)
    print(f"  Wrote {len(all_stress)} cost-stress results")

    # Cycle 8: Prop-Firm Validation
    print("\n--- Cycle 8: Prop-Firm Validation ---")
    all_prop = {}
    for sym, data, tf, costs in test_matrix:
        if data is None or len(data) < 100:
            continue
        for strat in strategies:
            strat_results = [r for r in all_exploration
                            if r.get("symbol") == sym and r.get("strategy") == strat
                            and r.get("timeframe") == tf and "error" not in r]
            if not strat_results:
                continue
            best = max(strat_results, key=lambda x: x.get("net_pnl", -99999))
            prop_result = cycle_8_prop_firm(sym, data, strat, costs, best.get("params", {}))
            if prop_result:
                all_prop[f"{sym}_{tf}_{strat}"] = prop_result
    with open(REPORT_DIR / "flow_edge_cycle_8_prop_validation.json", "w") as f:
        json.dump(all_prop, f, indent=2, default=str)
    print(f"  Wrote {len(all_prop)} prop-firm results")

    # Cycle 9: Final Holdout
    print("\n--- Cycle 9: Final Untouched Holdout ---")
    all_holdout = {}
    for sym, data, tf, costs in test_matrix:
        if data is None or len(data) < 100:
            continue
        for strat in strategies:
            strat_results = [r for r in all_exploration
                            if r.get("symbol") == sym and r.get("strategy") == strat
                            and r.get("timeframe") == tf and "error" not in r]
            if not strat_results:
                continue
            best = max(strat_results, key=lambda x: x.get("net_pnl", -99999))
            ho_result = cycle_9_holdout(sym, data, strat, costs, best.get("params", {}))
            if ho_result:
                all_holdout[f"{sym}_{tf}_{strat}"] = ho_result
    with open(REPORT_DIR / "flow_edge_cycle_9_holdout.json", "w") as f:
        json.dump(all_holdout, f, indent=2, default=str)
    print(f"  Wrote {len(all_holdout)} holdout results")

    # Final Gate + Cycle 10
    print("\n--- Final Gate ---")
    candidates = {}
    for key, wf in all_walkforward.items():
        wf_sum = wf.get("walk_forward")
        if wf_sum is None or isinstance(wf_sum, dict) and "error" in wf_sum:
            continue
        pooled_pf = wf_sum.get("pooled_pf") or 0
        pct_pos = wf_sum.get("pct_positive_windows") or 0
        net_pnl = wf_sum.get("pooled_net_pnl") or 0
        n_win = wf_sum.get("n_windows") or 0
        stress = all_stress.get(key, {}).get("cost_stress", [])
        stressed_positive = all((r.get("net_pnl", 0) > 0) for r in stress if "error" not in r) if stress else False
        ho = all_holdout.get(key, {})
        holdout_positive = ho.get("net_pnl", 0) > 0 if "error" not in ho else False
        prop = all_prop.get(key, {})
        prop_compliant = prop.get("compliant", False) and prop.get("result_positive", False)
        passed = (pooled_pf >= 1.2 and pct_pos >= 50 and net_pnl > 0 and n_win >= 10
                  and stressed_positive and holdout_positive and prop_compliant)
        candidates[key] = {"wf_summary": wf_sum, "cost_stress_passed": stressed_positive,
                           "holdout_positive": holdout_positive, "prop_firm_passed": prop_compliant,
                           "passed_final_gate": passed}

    readiness = {}
    for key, c in candidates.items():
        if c["passed_final_gate"]:
            readiness[key] = "PAPER_FORWARD_CANDIDATE"
        elif (c["wf_summary"].get("pooled_pf") or 0) > 1.0:
            readiness[key] = "RESEARCH_ONLY"
        else:
            readiness[key] = "REJECTED"

    with open(REPORT_DIR / "flow_edge_cycle_10_forward_readiness.md", "w") as f:
        f.write("# Cycle 10: Forward-Test Readiness\n\n## Final Gate Results\n\n")
        for key, status in readiness.items():
            f.write(f"- **{key}**: `{status}`\n")
        f.write("\n## Gate Criteria\n")
        f.write("- Pooled PF >= 1.2, positive-window pct >= 50%, net PnL > 0, windows >= 10\n")
        f.write("- Positive under +25% and +50% cost stress\n")
        f.write("- Positive untouched holdout\n")
        f.write("- Prop-firm compliant with positive PnL\n")

    print(f"\n=== Run {run_id} complete ===")
    print(f"Reports written to {REPORT_DIR}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())