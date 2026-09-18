"""SSRN Candidate #2: ATR-Normalised Medium-Term Breakout on US30."""
import json
from pathlib import Path
import pandas as pd
from app.services.research_strategies import generate_vwap_continuation_signal
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import split_chronological
from app.services.strategy_data import prepare_data
from app.services.cost_model import get_cost_model
from app.services.position_sizing import PositionSizer
from app.services.monte_carlo import run_bootstrap_mc
from app.services.audit import (
    InstrumentSpec, AuditedTrade, calculate_drawdown, cost_decomposition,
    verify_equity_curve, verify_risk_allocation,
)
from app.services.research_registry import StrategyRegistry
from app.services.ssrn_candidates import (
    CANDIDATE, create_vwap_candidate, register_candidate,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
US30_CSV = PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv"
INITIAL_EQUITY = 10000.0
RISK_PCT = 1.0

def _audit_trade_dicts(trades):
    audited, errors, equity = [], [], INITIAL_EQUITY
    for i, t in enumerate(trades):
        sd, pv = t["stop_distance"], t["point_value"]
        intended = t["intended_risk_usd"]
        raw = intended / (sd * pv) if sd and pv and sd > 0 else 0.0
        equity += t["net_pnl_usd"]
        audited.append(AuditedTrade(
            trade_id=i, signal_timestamp=t["signal_timestamp"],
            entry_timestamp=t["entry_timestamp"], exit_timestamp=t["exit_timestamp"],
            direction=t["direction"], signal_entry=t["entry_price"],
            filled_entry=t["entry_price"], stop_loss=t["stop_loss"],
            take_profit=t.get("take_profit"), exit_price=t["exit_price"],
            exit_reason=t["exit_reason"], equity_at_entry=t["equity_at_entry"],
            stop_distance_price=sd, atr_value=t["atr_value"],
            configured_risk_pct=RISK_PCT, intended_dollar_risk=intended,
            raw_size=raw, rounded_size=t["size"],
            actual_stop_risk_dollars=t["actual_risk_usd"],
            actual_risk_pct=t["risk_pct_of_equity"], spread_cost=t["spread_cost"],
            slippage_cost=t["slippage_cost"], commission_cost=t["commission_cost"],
            financing_cost=0.0, gross_pnl=t["gross_pnl_usd"], net_pnl=t["net_pnl_usd"],
            equity_after_exit=equity,
        ))
        recomputed = (t["gross_pnl_usd"] - t["spread_cost"] - t["slippage_cost"] - t["commission_cost"])
        if abs(recomputed - t["net_pnl_usd"]) > 0.01:
            errors.append(f"trade {i}: gross-net-cost mismatch ({recomputed:.4f} vs {t['net_pnl_usd']:.4f})")
    return audited, errors

def full_audit(trades, runner_max_dd):
    spec = InstrumentSpec.us30()
    audited, errors = _audit_trade_dicts(trades)
    eq = verify_equity_curve(audited, INITIAL_EQUITY)
    risk = verify_risk_allocation(audited, tolerance=0.05, lot_step=0.01)
    costs = cost_decomposition(audited)
    ind_dd, _ = calculate_drawdown([t.net_pnl for t in audited], INITIAL_EQUITY)
    overlaps, prev_exit = 0, None
    for t in audited:
        if prev_exit is not None and t.entry_timestamp <= prev_exit: overlaps += 1
        if t.exit_timestamp is not None: prev_exit = t.exit_timestamp
    lookahead = sum(1 for t in audited if t.entry_timestamp <= t.signal_timestamp)
    dd_match = abs(ind_dd - runner_max_dd) <= 0.05
    passed = (eq["verified"] and risk["verified"] and not errors and overlaps == 0 and lookahead == 0 and dd_match)
    return {"instrument_spec": spec.describe(), "n_trades": len(audited),
            "equity_verification": eq, "risk_allocation": risk, "cost_decomposition": costs,
            "independent_max_drawdown_pct": ind_dd, "runner_max_drawdown_pct": round(runner_max_dd, 4),
            "drawdown_match": dd_match, "overlapping_positions": overlaps,
            "lookahead_violations": lookahead, "accounting_errors": errors, "passed": passed}, audited

def load_us30():
    df = pd.read_csv(str(US30_CSV), parse_dates=["timestamp"], index_col="timestamp")
    df = df.sort_index().drop_duplicates(keep="first").rename(columns=str.lower)
    return df[["open", "high", "low", "close", "volume"]]

class VwapRunConfig:
    def __init__(self, er, xr, tr):
        self.vwap_session_start_utc = er.get("vwap_session_start_utc", "00:00")
        self.vwap_atr_fraction = float(er["vwap_atr_fraction"])
        self.atr_period = int(er.get("atr_period", 14))
        self.atr_stop_mult = float(xr["stop_loss_atr_multiple"])
        self.r_multiple = float(xr["take_profit_r_multiple"])
        self.exit_mode = "fixed_r"
        self.warmup_bars = max(self.atr_period + 60, 80)
        self.time_exit_bars = int(tr["max_holding_bars"])
        self.same_candle_tp_sl_rule = "lost"
    def params(self):
        return {k: v for k, v in vars(self).items() if not k.startswith("_")}

def build_config(candidate):
    tr = candidate.trading_rules
    return VwapRunConfig(tr.entry_rules, tr.exit_rules, tr.time_exit_rules)

def run_backtest(df, cfg, scenario="base", risk_pct=RISK_PCT, use_realistic_costs=True):
    symbol = "US30_BROKER_REALISTIC" if use_realistic_costs else "US30"
    cm = get_cost_model(symbol, scenario=scenario)
    sizer = PositionSizer(point_value=cm.profile.point_value, risk_per_trade_percent=risk_pct)
    return run_strategy_backtest(df, generate_vwap_continuation_signal, cfg, "US30",
        initial_equity=INITIAL_EQUITY, cost_model=cm, sizer=sizer,
        cost_efficiency_threshold=0.5, segment_name=scenario)

def assign_final_status(dev, stress, wf_results, holdout, mc):
    if dev.net_pnl < 0: return "FAIL_COSTS", "negative net expectancy in development"
    if dev.max_drawdown_pct > 50: return "FAIL_RISK", f"excessive drawdown ({dev.max_drawdown_pct:.1f}%)"
    for name, data in stress.items():
        if data["net_pnl"] < -5000: return "FAIL_STRESS", f"{name} stress too severe"
    if holdout.get("net_pnl", 0) < 0: return "FAIL_HOLDOUT", "holdout period negative"
    if mc.get("prob_negative_terminal", 1.0) > 0.9: return "FAIL_MC", "Monte Carlo overwhelmingly negative"
    return "PASS_EVIDENCE", "all validation gates passed"

def main():
    print("=" * 70)
    print("RESEARCH-ONLY | VWAP Directional Continuation on US30")
    print("Cost profile: US30_BROKER_REALISTIC (spread 1.0pts, slippage 0.3pts/side)")
    print("=" * 70)
    VWAP_CANDIDATE = create_vwap_candidate()
    reg = register_candidate(VWAP_CANDIDATE)
    entry = reg.get(VWAP_CANDIDATE.strategy_id)
    print(f"[1] Registered {entry.strategy_id} v{entry.version} status={entry.status}")
    df = load_us30()
    sr = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)
    print(f"[2] Data: {len(df)} bars  IS={len(sr.development)} VAL={len(sr.validation)} HO={len(sr.holdout)}")
    cfg = build_config(VWAP_CANDIDATE)
    smoke_df = prepare_data(df.iloc[:2000], "vwap", cfg)
    smoke = run_backtest(smoke_df, cfg)
    print(f"[3] Smoke: {smoke.n_trades} trades, gross={smoke.gross_pnl:.0f} net={smoke.net_pnl:.0f} pf={smoke.profit_factor} dd={smoke.max_drawdown_pct:.1f}%")
    reg.update_status(VWAP_CANDIDATE.strategy_id, "smoke_tested", "smoke test on 2000-bar sample")
    dev_df = prepare_data(sr.development, "vwap", cfg)
    dev = run_backtest(dev_df, cfg)
    print(f"[4] Dev: {dev.n_trades} trades, gross={dev.gross_pnl:.0f} net={dev.net_pnl:.0f} pf={dev.profit_factor} dd={dev.max_drawdown_pct:.1f}%")
    report, audited = full_audit(dev.trades, dev.max_drawdown_pct)
    print(f"[5] Audit passed={report['passed']} dd_ind={report['independent_max_drawdown_pct']:.1f}% risk_ok={report['risk_allocation']['verified']} errors={report['accounting_errors'][:2]}")
    if not report["passed"]:
        print("    AUDIT FAILED -> candidate rejected")
        reg.update_status(VWAP_CANDIDATE.strategy_id, "rejected", "audit failure")
        return
    reg.update_status(VWAP_CANDIDATE.strategy_id, "development_tested", "audit passed on in-sample")
    print("[6] Status -> development_tested")
    out = Path("reports/audit_artifacts") / VWAP_CANDIDATE.strategy_id
    out.mkdir(parents=True, exist_ok=True)
    (out / "audit_report.json").write_text(json.dumps(report, indent=2, default=str))
    dev_summary = {
        "segment": dev.segment, "initial_equity": dev.initial_equity, "final_equity": dev.final_equity,
        "gross_pnl": dev.gross_pnl, "net_pnl": dev.net_pnl, "total_fees": dev.total_fees,
        "spread_cost": dev.spread_cost, "slippage_cost": dev.slippage_cost,
        "commission_cost": dev.commission_cost, "financing_cost": dev.financing_cost,
        "n_trades": dev.n_trades, "n_won": dev.n_won, "n_lost": dev.n_lost,
        "win_rate": dev.win_rate, "profit_factor": dev.profit_factor,
        "expectancy": dev.expectancy, "max_drawdown_pct": dev.max_drawdown_pct,
        "avg_holding_bars": dev.avg_holding_bars,
        "long_trades": dev.long_trades, "short_trades": getattr(dev, "short_trades", None),
        "data_split": {
            "dev_range": [str(sr.development.index[0]), str(sr.development.index[-1])],
            "val_range": [str(sr.validation.index[0]), str(sr.validation.index[-1])],
            "holdout_range": [str(sr.holdout.index[0]), str(sr.holdout.index[-1])],
            "sufficient_for_validation": sr.sufficient_for_validation, "warnings": list(sr.warnings),
        }, "config": cfg.params(), "strategy_id": VWAP_CANDIDATE.strategy_id,
        "version": VWAP_CANDIDATE.version, "source": VWAP_CANDIDATE.source_thesis.source, "research_only": True,
    }
    (out / "dev_metrics.json").write_text(json.dumps(dev_summary, indent=2, default=str))
    (out / "trade_log.csv").write_text(pd.DataFrame(dev.trades).to_csv(index=False))
    print(f"[7] Artifacts -> {out}")
    stress = {}
    for scenario in ("stress_25", "stress_50", "severe"):
        r = run_backtest(dev_df, cfg, scenario=scenario, use_realistic_costs=True)
        stress[scenario] = {"net_pnl": round(r.net_pnl, 2), "expectancy": round(r.expectancy, 4),
                            "profit_factor": r.profit_factor, "max_drawdown_pct": round(r.max_drawdown_pct, 2), "n_trades": r.n_trades}
        print(f"[8] {scenario}: net={r.net_pnl:.0f} pf={r.profit_factor} dd={r.max_drawdown_pct:.1f}%")
    (out / "cost_stress.json").write_text(json.dumps(stress, indent=2))
    wf_results = []
    n_windows = 2
    window_size = len(sr.development) // n_windows
    for i in range(n_windows):
        start = sr.development.index[i * window_size]
        end = sr.development.index[min((i + 1) * window_size, len(sr.development) - 1)]
        wf_df = prepare_data(sr.development.loc[start:end], "vwap", cfg)
        wf_res = run_backtest(wf_df, cfg)
        wf_results.append({"window": i + 1, "bars": len(wf_df), "n_trades": wf_res.n_trades,
                           "net_pnl": round(wf_res.net_pnl, 2), "profit_factor": wf_res.profit_factor})
        print(f"[9] wf_{i+1}: bars={len(wf_df)} trades={wf_res.n_trades} net={wf_res.net_pnl:.0f} pf={wf_res.profit_factor}")
    total_net = sum(w["net_pnl"] for w in wf_results)
    total_abs = sum(abs(w["net_pnl"]) for w in wf_results)
    pooled_pf = total_net / total_abs if total_abs > 0 else 0
    (out / "walk_forward.json").write_text(json.dumps({"windows": wf_results, "pooled_profit_factor": round(pooled_pf, 4), "note": "VWAP continuation walk-forward on development set"}, indent=2))
    ho_df = prepare_data(sr.holdout, "vwap", cfg)
    hres = run_backtest(ho_df, cfg)
    holdout = {"bars": len(ho_df), "n_trades": hres.n_trades, "net_pnl": round(hres.net_pnl, 2),
               "profit_factor": hres.profit_factor, "expectancy": round(hres.expectancy, 4),
               "max_drawdown_pct": round(hres.max_drawdown_pct, 2)}
    print(f"[10] Holdout: trades={hres.n_trades} net={hres.net_pnl:.0f} pf={hres.profit_factor} dd={hres.max_drawdown_pct:.1f}%")
    (out / "holdout.json").write_text(json.dumps(holdout, indent=2))
    mc = run_bootstrap_mc(dev.trades, initial_equity=INITIAL_EQUITY, n_simulations=5000, seed=42, drawdown_limit_percent=25.0)
    mc_summary = {"method": mc.method, "n_simulations": mc.n_simulations, "seed": mc.seed,
                  "median_terminal_equity": round(mc.median_terminal_equity, 2), "p05_terminal_equity": round(mc.p05_terminal_equity, 2),
                  "p95_terminal_equity": round(mc.p95_terminal_equity, 2), "median_max_drawdown_pct": round(mc.median_max_drawdown * 100, 2),
                  "p95_max_drawdown_pct": round(mc.p95_max_drawdown * 100, 2), "p95_losing_streak": mc.p95_losing_streak,
                  "prob_negative_terminal": round(mc.prob_negative_terminal, 4)}
    print(f"[11] MC: median_term={mc_summary['median_terminal_equity']:.0f} p95_dd={mc_summary['p95_max_drawdown_pct']:.1f}% P(neg)={mc_summary['prob_negative_terminal']:.3f}")
    (out / "monte_carlo.json").write_text(json.dumps(mc_summary, indent=2))
    final_status, reason = assign_final_status(dev, stress, wf_results, holdout, mc)
    reg.update_status(VWAP_CANDIDATE.strategy_id, final_status, reason)
    (out / "final_status.json").write_text(json.dumps({"strategy_id": VWAP_CANDIDATE.strategy_id, "final_status": final_status, "reason": reason, "research_only": True, "live_execution_enabled": False}, indent=2))
    print(f"[12] FINAL STATUS: {final_status} -- {reason}")

if __name__ == "__main__":
    main()
