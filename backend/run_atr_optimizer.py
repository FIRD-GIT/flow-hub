
import json, sys
from pathlib import Path
from app.services.research_strategies import generate_atr_breakout_signal
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import DukascopyDataSplitter as DTS
from app.services.cost_model import get_cost_model, DEFAULT_PROFILES
from app.services.position_sizing import PositionSizer

PROJECT_ROOT = Path(".")
US30_CSV = PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv"
XAUUSD_CSV = PROJECT_ROOT / "data" / "dukascopy" / "XAUUSD_1h.csv"
INITIAL_EQUITY = 10000.0
RISK_PCT = 1.0

def make_config(lookback, breakout_frac, stop_mult, r_mult, max_holding=50):
    class Cfg:
        lookback = lookback
        atr_period = 14
        breakout_atr_fraction = breakout_frac
        atr_stop_mult = stop_mult
        r_multiple = r_mult
        time_exit_bars = max_holding
        exit_mode = "fixed_r"
    return Cfg()

def simple_audit(trades, symbol):
    spec = DEFAULT_PROFILES.get(symbol, DEFAULT_PROFILES["US30"])
    pv = spec.point_value
    n = len(trades)
    if n == 0:
        return {"n_trades": 0, "error": "no trades"}
    gross = costs = net = 0
    n_won = n_lost = 0
    equity = peak = max_dd = 0
    for t in trades:
        sd = t["stop_distance"]
        g = t["gross_pnl_usd"]
        c = t["spread_cost"] + t["slippage_cost"] + t["commission_cost"]
        net_p = g - c
        gross += g
        costs += c
        net += net_p
        if net_p > 0: n_won += 1
        else: n_lost += 1
        equity += net_p
        peak = max(peak, equity)
        dd = (peak - equity) / peak * 100 if peak > 0 else 0
        max_dd = max(max_dd, dd)
    pf = abs(gross / costs) if costs > 0 else float("inf")
    return {
        "n_trades": n, "n_won": n_won, "n_lost": n_lost,
        "win_rate": round(n_won/n*100, 2) if n > 0 else 0,
        "gross_pnl": round(gross, 2), "total_fees": round(costs, 2),
        "net_pnl": round(net, 2), "profit_factor": round(pf, 4),
        "gross_per_trade": round(gross/n, 2) if n > 0 else 0,
        "fees_per_trade": round(costs/n, 2) if n > 0 else 0,
        "net_per_trade": round(net/n, 2) if n > 0 else 0,
        "max_drawdown_pct": round(max_dd, 2),
    }

def run_sweep(symbol, csv_path, param_combos):
    print(f"
{'='*70}")
    print(f"  SWEEP: {symbol}")
    print(f"{'='*70}")
    sr = DTS.split_chronological(csv_path)
    results = []
    for combo in param_combos:
        cfg = make_config(**combo)
        try:
            res = run_strategy_backtest(
                sr.development, generate_atr_breakout_signal, cfg, symbol,
                initial_equity=INITIAL_EQUITY, cost_model=get_cost_model(symbol),
                sizer=PositionSizer(point_value=DEFAULT_PROFILES[symbol].point_value,
                                    risk_per_trade_percent=RISK_PCT),
                cost_efficiency_threshold=0.5, segment_name="dev"
            )
            metrics = simple_audit(res.trades, symbol)
            metrics["params"] = combo
            metrics["dev_net_pnl"] = round(res.net_pnl, 2)
            results.append(metrics)
            p = combo
            print(f"  {p}: trades={metrics['n_trades']} gross=${metrics['gross_pnl']:.0f} net=${metrics['net_pnl']:.0f} pf={metrics['profit_factor']:.4f} dd={metrics['max_drawdown_pct']:.1f}%")
        except Exception as e:
            print(f"  {combo}: ERROR - {e}")
            results.append({"params": combo, "error": str(e)})
    results.sort(key=lambda x: x.get("net_pnl", -999999), reverse=True)
    print(f"
  TOP 5:")
    for r in results[:5]:
        if "error" not in r:
            p = r["params"]
            print(f"    {p}: net=${r['net_pnl']:.0f} pf={r['profit_factor']:.4f} trades={r['n_trades']} dd={r['max_drawdown_pct']:.1f}%")
    return results

def main():
    param_combos = [
        {"lookback": 40, "breakout_frac": 0.3, "stop_mult": 2.0, "r_mult": 2.5, "max_holding": 0},
        {"lookback": 60, "breakout_frac": 0.5, "stop_mult": 2.5, "r_mult": 3.0, "max_holding": 50},
        {"lookback": 80, "breakout_frac": 0.5, "stop_mult": 3.0, "r_mult": 3.0, "max_holding": 50},
        {"lookback": 60, "breakout_frac": 0.8, "stop_mult": 2.5, "r_mult": 4.0, "max_holding": 50},
        {"lookback": 80, "breakout_frac": 0.8, "stop_mult": 3.0, "r_mult": 4.0, "max_holding": 50},
        {"lookback": 50, "breakout_frac": 0.5, "stop_mult": 2.5, "r_mult": 3.0, "max_holding": 30},
        {"lookback": 60, "breakout_frac": 0.3, "stop_mult": 2.0, "r_mult": 3.0, "max_holding": 50},
    ]
    us30_results = run_sweep("US30", US30_CSV, param_combos)
    xau_results = run_sweep("XAUUSD", XAUUSD_CSV, param_combos)
    us30_valid = [r for r in us30_results if "error" not in r and r.get("net_pnl", -999999) > 0]
    if us30_valid:
        best = max(us30_valid, key=lambda x: x["net_pnl"])
        print(f"
BEST US30: {best['params']} net=${best['net_pnl']:.0f} pf={best['profit_factor']:.4f} trades={best['n_trades']}")
    xau_valid = [r for r in xau_results if "error" not in r and r.get("net_pnl", -999999) > 0]
    if xau_valid:
        best = max(xau_valid, key=lambda x: x["net_pnl"])
        print(f"
BEST XAUUSD: {best['params']} net=${best['net_pnl']:.0f} pf={best['profit_factor']:.4f} trades={best['n_trades']}")

if __name__ == "__main__":
    main()
