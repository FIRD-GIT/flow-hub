#!/usr/bin/env python3
import csv
import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path("/Users/firdab/Desktop/flow-hub")
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.services.backtest_engine import BacktestConfig, run_backtest
from app.services.strategy_data import prepare_data

REPORT_DIR = PROJECT_ROOT / "reports"
REPORT_DIR.mkdir(exist_ok=True)

COSTS = {
    "US30": {"fee": 0.02, "slippage": 0.02},
    "XAUUSD": {"fee": 0.04, "slippage": 0.03},
}

DEFAULT_PARAMS = {
    "htf_trend": {"htf_ema_period": 50, "pullback_ema_period": 20, "atr_stop_mult": 2.5, "r_multiple": 3.0, "pullback_buffer": 0.002},
    "orb": {"orb_minutes": 60, "orb_session_start_utc": "14:30", "atr_stop_mult": 2.0, "r_multiple": 2.5},
    "vol_momentum": {"mom_period": 10, "vol_lookback": 100, "vol_pct_low": 20.0, "vol_pct_high": 80.0, "atr_stop_mult": 2.0, "r_multiple": 2.5},
    "mr_regime": {"rsi_period": 14, "rsi_oversold": 30.0, "rsi_overbought": 70.0, "chop_lookback": 50, "chop_threshold": 0.25, "mr_target_mult": 1.5},
}

NEIGHBOUR_PARAMS = {
    "htf_trend": {"htf_ema_period": 30, "pullback_ema_period": 15, "atr_stop_mult": 2.0, "r_multiple": 2.5, "pullback_buffer": 0.002},
    "orb": {"orb_minutes": 120, "orb_session_start_utc": "14:30", "atr_stop_mult": 2.0, "r_multiple": 2.5},
    "vol_momentum": {"mom_period": 20, "vol_lookback": 100, "vol_pct_low": 20.0, "vol_pct_high": 80.0, "atr_stop_mult": 2.0, "r_multiple": 2.5},
    "mr_regime": {"rsi_period": 14, "rsi_oversold": 25.0, "rsi_overbought": 75.0, "chop_lookback": 50, "chop_threshold": 0.25, "mr_target_mult": 1.5},
}

STRATEGIES = ["htf_trend", "orb", "vol_momentum", "mr_regime"]


def make_config(symbol, strategy, params, costs):
    kw = dict(symbols=[symbol], strategy=strategy, lookback_days=36500,
              fee_percent_per_side=costs["fee"],
              slippage_percent_per_side=costs["slippage"], regime_tag=True)
    kw.update(params or {})
    return BacktestConfig(**kw)


def run_prepared(df, symbol, strategy, params, costs):
    cfg = make_config(symbol, strategy, params, costs)
    prepared = {symbol: prepare_data(df, cfg.strategy, cfg)}
    return run_backtest(prepared, cfg)


def pf_of(result):
    trades = result.get("trades", [])
    gp = sum(t["net_pnl_usd"] for t in trades if t["net_pnl_usd"] > 0)
    gl = abs(sum(t["net_pnl_usd"] for t in trades if t["net_pnl_usd"] < 0))
    return round(gp / gl, 3) if gl > 0 else None


def metrics(result):
    s = result["summary"]
    return {
        "trades": s["executed_trades"], "won": s["won_trades"], "lost": s["lost_trades"],
        "net_pnl": round(s["net_pnl_usd"], 2), "gross_pnl": round(s["gross_pnl_usd"], 2),
        "fees": round(s["total_fees_usd"], 2),
        "win_rate": round(s["win_rate_percent"], 1),
        "max_dd": round(s["maximum_drawdown_percent"], 2),
        "profit_factor": pf_of(result),
        "expectancy": round(s["net_pnl_usd"] / max(s["executed_trades"], 1), 2),
    }


def load_us30():
    df = pd.read_csv(PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv",
                     index_col=0, parse_dates=True)
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna()


def load_xau_1h_capped(n=20000):
    from app.services.hf_data_loader import load_hf_ohlc
    df = load_hf_ohlc("XAUUSD", "1h")
    return df.iloc[-n:] if len(df) > n else df


def walk_forward(dev, symbol, strategy, params, costs, n_windows=12):
    n = len(dev)
    wins = []
    for i in range(n_windows):
        a = int(n * i / n_windows)
        b = int(n * (i + 1) / n_windows)
        seg = dev.iloc[a:b]
        if len(seg) < 50:
            continue
        try:
            res = run_prepared(seg, symbol, strategy, params, costs)
            m = metrics(res)
            m["window"] = i + 1
            m["bars"] = len(seg)
            m["start"] = str(seg.index[0])
            m["end"] = str(seg.index[-1])
            wins.append(m)
        except Exception as e:
            wins.append({"window": i + 1, "error": str(e)})
    ok = [w for w in wins if "error" not in w]
    tot_net = sum(w["net_pnl"] for w in ok)
    tot_tr = sum(w["trades"] for w in ok)
    gp = sum(w["net_pnl"] for w in ok if w["net_pnl"] > 0)
    gl = abs(sum(w["net_pnl"] for w in ok if w["net_pnl"] < 0))
    pfs = [w["profit_factor"] for w in ok if w.get("profit_factor")]
    pos = sum(1 for w in ok if w["net_pnl"] > 0)
    return {"windows": wins, "summary": {
        "n_windows": len(ok), "total_net": round(tot_net, 2),
        "total_trades": tot_tr,
        "pooled_pf_proxy": round(gp / gl, 3) if gl > 0 else None,
        "min_window_pf": min(pfs) if pfs else None,
        "pct_positive": round(100 * pos / max(len(ok), 1), 1),
        "worst_window": min((w["net_pnl"] for w in ok), default=None)}}


def cycle5(datasets):
    rows = []
    for sym, df, tf, costs in datasets:
        split = int(len(df) * 0.85)
        dev = df.iloc[:split]
        for strat in STRATEGIES:
            pairs = [("default", DEFAULT_PARAMS[strat]),
                     ("neighbour", NEIGHBOUR_PARAMS[strat])]
            for tag, params in pairs:
                try:
                    res = run_prepared(dev, sym, strat, params, costs)
                    m = metrics(res)
                    m.update({"symbol": sym, "timeframe": tf,
                              "strategy": strat, "variant": tag,
                              "params": params, "dev_bars": len(dev),
                              "dev_start": str(dev.index[0]),
                              "dev_end": str(dev.index[-1])})
                except Exception as e:
                    m = {"symbol": sym, "timeframe": tf,
                         "strategy": strat, "variant": tag,
                         "error": str(e)}
                rows.append(m)
                print("  C5 %s %s %s net=%s PF=%s n=%s" % (
                    sym, strat, tag, m.get("net_pnl"),
                    m.get("profit_factor"), m.get("trades")), flush=True)
    with open(REPORT_DIR / "flow_edge_cycle_5_exploration.json", "w") as f:
        json.dump(rows, f, indent=2, default=str)
    keys = ["symbol", "timeframe", "strategy", "variant", "trades",
            "won", "lost", "net_pnl", "gross_pnl", "fees", "win_rate",
            "max_dd", "profit_factor", "expectancy", "dev_bars"]
    with open(REPORT_DIR / "flow_edge_cycle_5_exploration.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("wrote cycle 5", flush=True)
    return rows


def cycle6(datasets):
    out = {}
    for sym, df, tf, costs in datasets:
        split = int(len(df) * 0.85)
        dev = df.iloc[:split]
        for strat in STRATEGIES:
            print("  C6 %s %s..." % (sym, strat), flush=True)
            wf = walk_forward(dev, sym, strat, DEFAULT_PARAMS[strat], costs, 12)
            out["%s_%s_%s" % (sym, tf, strat)] = wf
            print("    pooled=%s pospct=%s net=%s" % (
                wf["summary"]["pooled_pf_proxy"],
                wf["summary"]["pct_positive"],
                wf["summary"]["total_net"]), flush=True)
    with open(REPORT_DIR / "flow_edge_cycle_6_walkforward.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print("wrote cycle 6", flush=True)
    return out


def cycle7(datasets):
    out = {}
    for sym, df, tf, costs in datasets:
        split = int(len(df) * 0.85)
        dev = df.iloc[:split]
        for strat in STRATEGIES:
            entry = {"cost_stress": [], "neighbour": None}
            for mult in [1.0, 1.25, 1.50]:
                c = {"fee": costs["fee"] * mult,
                     "slippage": costs["slippage"] * mult}
                try:
                    m = metrics(run_prepared(
                        dev, sym, strat, DEFAULT_PARAMS[strat], c))
                    m["cost_mult"] = mult
                except Exception as e:
                    m = {"cost_mult": mult, "error": str(e)}
                entry["cost_stress"].append(m)
            try:
                entry["neighbour"] = metrics(run_prepared(
                    dev, sym, strat, NEIGHBOUR_PARAMS[strat], costs))
            except Exception as e:
                entry["neighbour"] = {"error": str(e)}
            try:
                res = run_prepared(dev, sym, strat,
                                   DEFAULT_PARAMS[strat], costs)
                tr = sorted(res.get("trades", []),
                            key=lambda t: t["net_pnl_usd"], reverse=True)
                drop = sum(t["net_pnl_usd"] for t in tr[:3])
                tot = sum(t["net_pnl_usd"] for t in tr)
                entry["top3_concentration"] = round(
                    drop / max(abs(tot), 1e-9), 3)
                entry["net_ex_top3"] = round(tot - drop, 2)
            except Exception:
                entry["top3_concentration"] = None
            out["%s_%s_%s" % (sym, tf, strat)] = entry
            print("  C7 %s %s top3=%s" % (
                sym, strat, entry.get("top3_concentration")), flush=True)
    with open(REPORT_DIR / "flow_edge_cycle_7_robustness.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print("wrote cycle 7", flush=True)
    return out


def cycle8(datasets):
    out = {}
    for sym, df, tf, costs in datasets:
        split = int(len(df) * 0.85)
        dev = df.iloc[:split]
        for strat in STRATEGIES:
            try:
                res = run_prepared(dev, sym, strat,
                                   DEFAULT_PARAMS[strat], costs)
                tr = res.get("trades", [])
                cap = res["summary"]["initial_capital"]
                daily = {}
                for t in tr:
                    ts = t.get("signal_timestamp") or t.get(
                        "entry_timestamp")
                    if ts is None:
                        continue
                    d = pd.Timestamp(ts).date()
                    daily[d] = daily.get(d, 0) + t["net_pnl_usd"]
                vals = [(p / cap * 100) for p in daily.values()]
                maxdl = min(vals, default=0)
                maxdd = res["summary"]["maximum_drawdown_percent"]
                viol = [str(d) for d, p in daily.items()
                        if p / cap * 100 < -5.0]
                out["%s_%s_%s" % (sym, tf, strat)] = {
                    "compliant": len(viol) == 0 and maxdd <= 10.0
                    and len(daily) >= 5,
                    "total_pnl": round(res["summary"]["net_pnl_usd"], 2),
                    "max_daily_loss_pct": round(maxdl, 2),
                    "max_dd_pct": round(maxdd, 2),
                    "n_days": len(daily), "daily_violations": viol,
                    "result_positive": res["summary"]["net_pnl_usd"] > 0}
            except Exception as e:
                out["%s_%s_%s" % (sym, tf, strat)] = {"error": str(e)}
    with open(REPORT_DIR / "flow_edge_cycle_8_prop_validation.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print("wrote cycle 8", flush=True)
    return out


def cycle9(datasets):
    out = {}
    for sym, df, tf, costs in datasets:
        split = int(len(df) * 0.85)
        ho = df.iloc[split:]
        for strat in STRATEGIES:
            try:
                res = run_prepared(ho, sym, strat,
                                   DEFAULT_PARAMS[strat], costs)
                m = metrics(res)
                m.update({"holdout_bars": len(ho),
                          "holdout_start": str(ho.index[0]),
                          "holdout_end": str(ho.index[-1])})
            except Exception as e:
                m = {"error": str(e)}
            out["%s_%s_%s" % (sym, tf, strat)] = m
            print("  C9 %s %s net=%s PF=%s n=%s" % (
                sym, strat, m.get("net_pnl"),
                m.get("profit_factor"), m.get("trades")), flush=True)
    with open(REPORT_DIR / "flow_edge_cycle_9_holdout.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print("wrote cycle 9 DONE", flush=True)
    return out


def main():
    print("=== FLOW Edge Discovery (lite) ===", flush=True)
    us30 = load_us30()
    xau = load_xau_1h_capped(20000)
    print("US30 %d bars" % len(us30), flush=True)
    print("XAU 1h capped %d bars" % len(xau), flush=True)
    datasets = [("US30", us30, "1h", COSTS["US30"]),
                ("XAUUSD", xau, "1h", COSTS["XAUUSD"])]
    cycle5(datasets)
    cycle6(datasets)
    cycle7(datasets)
    cycle8(datasets)
    cycle9(datasets)


if __name__ == "__main__":
    main()





