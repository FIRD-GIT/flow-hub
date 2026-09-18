#!/usr/bin/env python3
"""Generate and run ATR Breakout parameter optimization."""
import subprocess, sys, pandas as pd

# Write the optimizer as a separate file using a template
optimizer_code = '''import sys
sys.path.insert(0, ".")
from pathlib import Path
import pandas as pd
from app.services.research_strategies import generate_atr_breakout_signal
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import split_chronological
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES
from app.services.position_sizing import PositionSizer

US30 = Path("/Users/firdab/Desktop/flow-hub/data/dukascopy/US30_1h.csv")
XAU_1M = Path("/Users/firdab/Desktop/flow-hub/data/hf_cache/XAUUSD_1m.csv")

class Cfg:
    def __init__(self, lb, bf, sm, rm, mh=50):
        self.lookback = lb
        self.atr_period = 14
        self.breakout_atr_fraction = bf
        self.atr_stop_mult = sm
        self.r_multiple = rm
        self.time_exit_bars = mh
        self.exit_mode = "fixed_r"

def audit(trades, sym, initial_equity=10000):
    n = len(trades)
    if n == 0:
        return {"n_trades": 0, "n_won": 0, "n_lost": 0, "win_rate": 0.0,
                "gross": 0, "costs": 0, "net": 0, "pf": 0.0, "gpt": 0.0,
                "fpt": 0.0, "npt": 0.0, "dd": 0.0}
    g = c = nt = 0; w = l = 0; eq = peak = initial_equity; mdd = 0
    for t in trades:
        gg = t["gross_pnl_usd"]
        cc = t["spread_cost"] + t["slippage_cost"] + t["commission_cost"]
        np_ = gg - cc
        g += gg; c += cc; nt += np_
        if np_ > 0: w += 1
        else: l += 1
        eq += np_
        peak = max(peak, eq)
        d = (peak - eq)/peak*100 if peak > 0 else 0
        mdd = max(mdd, d)
    pf = abs(g/c) if c > 0 else 999
    return {"n_trades": n, "n_won": w, "n_lost": l, "win_rate": round(w/n*100,1),
            "gross": round(g), "costs": round(c), "net": round(nt),
            "pf": round(pf,4), "gpt": round(g/n,2), "fpt": round(c/n,2),
            "npt": round(nt/n,2), "dd": round(mdd,2)}

def load_us30():
    df = pd.read_csv(US30, parse_dates=[0], index_col=0)
    df = df.sort_index().drop_duplicates(keep="first").rename(columns=str.lower)
    return df[["open", "high", "low", "close", "volume"]]

def load_xau_1h():
    df = pd.read_csv(XAU_1M)
    rename = {c: c.strip("<>").lower() for c in df.columns}
    df = df.rename(columns=rename)
    dt_col = "datetime" if "datetime" in df.columns else df.columns[0]
    df[dt_col] = pd.to_datetime(df[dt_col])
    df = df.set_index(dt_col)
    df.index.name = "datetime"
    if "tickvol" in df.columns:
        df = df.rename(columns={"tickvol": "volume"})
    keep = [c for c in ["open", "high", "low", "close", "volume"] if c in df.columns]
    df = df[keep].sort_index()
    df = df[~df.index.duplicated(keep="first")]
    return df.resample("1h").agg({
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum"
    }).dropna()

def sweep(sym, csv):
    print(f"\\n{'='*60}\\n  SWEEP: {sym}\\n{'='*60}")
    df = load_us30() if sym == "US30" else load_xau_1h()
    sr = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)
    combos = [
        (40,0.3,2.0,2.5,0), (60,0.5,2.5,3.0,50), (80,0.5,3.0,3.0,50),
        (60,0.8,2.5,4.0,50), (80,0.8,3.0,4.0,50), (50,0.5,2.5,3.0,30),
        (60,0.3,2.0,3.0,50),
    ]
    results = []
    for combo in combos:
        cfg = Cfg(*combo)
        try:
            dev_data = sr.development
            res = run_strategy_backtest(
                dev_data, generate_atr_breakout_signal, cfg, sym,
                initial_equity=10000, cost_model=get_cost_model(sym),
                sizer=PositionSizer(point_value=DEFAULT_PROFILES[sym].point_value,
                                    risk_per_trade_percent=1.0),
                cost_efficiency_threshold=0.5, segment_name="dev")
            m = audit(res.trades, sym, initial_equity=10000)
            m["params"] = combo
            m["dev_net"] = round(res.net_pnl, 2)
            
            # --- Evaluate on validation segment ---
            val_data = sr.validation
            try:
                res_val = run_strategy_backtest(
                    val_data, generate_atr_breakout_signal, cfg, sym,
                    initial_equity=10000, cost_model=get_cost_model(sym),
                    sizer=PositionSizer(point_value=DEFAULT_PROFILES[sym].point_value,
                                        risk_per_trade_percent=1.0),
                    cost_efficiency_threshold=0.5, segment_name="val")
                m_val = audit(res_val.trades, sym, initial_equity=10000)
                m_val["val_net"] = round(res_val.net_pnl, 2)
                m_val["val_trades"] = res_val.n_trades
            except Exception as e:
                m_val = {"val_net": None, "val_trades": 0, "val_error": str(e)}
            
            # --- Evaluate on holdout segment ---
            holdout_data = sr.holdout
            try:
                res_ho = run_strategy_backtest(
                    holdout_data, generate_atr_breakout_signal, cfg, sym,
                    initial_equity=10000, cost_model=get_cost_model(sym),
                    sizer=PositionSizer(point_value=DEFAULT_PROFILES[sym].point_value,
                                        risk_per_trade_percent=1.0),
                    cost_efficiency_threshold=0.5, segment_name="holdout")
                m_ho = audit(res_ho.trades, sym, initial_equity=10000)
                m_ho["holdout_net"] = round(res_ho.net_pnl, 2)
                m_ho["holdout_trades"] = res_ho.n_trades
            except Exception as e:
                m_ho = {"holdout_net": None, "holdout_trades": 0, "holdout_error": str(e)}
            
            m.update({"val_net": m_val.get("val_net"), "val_trades": m_val.get("val_trades"),
                      "holdout_net": m_ho.get("holdout_net"), "holdout_trades": m_ho.get("holdout_trades")})
            results.append(m)
            print(f"  lb={combo[0]} bf={combo[1]} sm={combo[2]} rm={combo[3]} mh={combo[4]}: "
                  f"trades={m['n_trades']} gross=${m['gross']} net=${m['net']} pf={m['pf']}")
            if m_val.get("val_net") is not None:
                print(f"    val: net=${m_val['val_net']} trades={m_val['val_trades']}")
            if m_ho.get("holdout_net") is not None:
                print(f"    holdout: net=${m_ho['holdout_net']} trades={m_ho['holdout_trades']}")
        except Exception as e:
            print(f"  ERROR {combo}: {e}")
            results.append({"params": combo, "dev_net": None, "val_net": None, "holdout_net": None,
                           "n_trades": 0, "pf": 0, "dd": 0})
    results.sort(key=lambda x: x.get("net", -999999) or 0, reverse=True)
    print("\\n  TOP 3 (dev net):")
    for r in results[:3]:
        if r.get("n_trades", 0) > 0 and r.get("dev_net") is not None:
            p = r["params"]
            print(f"    {p}: dev_net=${r['dev_net']} val_net=${r.get('val_net', 'N/A')} "
                  f"holdout_net=${r.get('holdout_net', 'N/A')} trades={r['n_trades']} pf={r['pf']} dd={r['dd']}%")
    return results

us30_r = sweep("US30", US30)
xau_r = sweep("XAUUSD", XAU_1M)

valid = [r for r in us30_r if r.get("n_trades", 0) > 0 and r.get("dev_net", 0) > 0]
if valid:
    b = max(valid, key=lambda x: x["dev_net"])
    print(f"\\nBEST US30 (dev-optimized): {b['params']} dev_net=${b['dev_net']} pf={b['pf']} trades={b['n_trades']}")

    # --- Holdout validation of best US30 config ---
    best_params = b["params"]
    try:
        sr = split_chronological(load_us30(), dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)
        cfg = Cfg(*best_params)
        holdout_data = sr.holdout
        res_ho = run_strategy_backtest(
            holdout_data, generate_atr_breakout_signal, cfg, "US30",
            initial_equity=10000, cost_model=get_cost_model("US30"),
            sizer=PositionSizer(point_value=DEFAULT_PROFILES["US30"].point_value,
                                risk_per_trade_percent=1.0),
            cost_efficiency_threshold=0.5, segment_name="holdout")
        m_ho = audit(res_ho.trades, "US30", initial_equity=10000)
        print(f"  Holdout validation for {best_params}: net=${m_ho['net']} trades={m_ho['n_trades']} pf={m_ho['pf']} dd={m_ho['dd']}%")

        val_data = sr.validation
        res_val = run_strategy_backtest(
            val_data, generate_atr_breakout_signal, cfg, "US30",
            initial_equity=10000, cost_model=get_cost_model("US30"),
            sizer=PositionSizer(point_value=DEFAULT_PROFILES["US30"].point_value,
                                risk_per_trade_percent=1.0),
            cost_efficiency_threshold=0.5, segment_name="val")
        m_val = audit(res_val.trades, "US30", initial_equity=10000)
        print(f"  Validation for {best_params}: net=${m_val['net']} trades={m_val['n_trades']} pf={m_val['pf']} dd={m_val['dd']}%")
    except Exception as e:
        print(f"  Holdout validation ERROR: {e}")

valid = [r for r in xau_r if r.get("n_trades", 0) > 0 and r.get("dev_net", 0) > 0]
if valid:
    b = max(valid, key=lambda x: x["dev_net"])
    print(f"\\nBEST XAUUSD (dev-optimized): {b['params']} dev_net=${b['dev_net']} pf={b['pf']} trades={b['n_trades']}")
'''
with open("/Users/firdab/Desktop/flow-hub/backend/run_atr_opt.py", "w") as f:
    f.write(optimizer_code.strip())
print("Written run_atr_opt.py")
