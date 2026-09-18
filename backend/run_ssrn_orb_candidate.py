"""SSRN Candidate #1: Volatility-conditioned ORB on US30 — full audited pipeline.

RESEARCH-ONLY. Implements the gated 14-step research-to-strategy process.
No live execution, no broker orders, no automatic paper-ready promotion.

Source (verified): Zarattini & Aziz, "Can Day Trading Really Be Profitable?"
(SSRN 4416622) — 5-min ORB on QQQ/TQQQ with leverage. Adapted here as a
coarse hourly-bar proxy on US30 CFD data; documented transfer limitations
apply (instrument, bar granularity, leverage scheme, execution model).
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from app.services.research_strategies import generate_orb_signal
from app.services.research_runner import run_strategy_backtest
from app.services.data_splitter import split_chronological, data_quality_report
from app.services.strategy_data import prepare_data
from app.services.cost_model import get_cost_model
from app.services.position_sizing import PositionSizer
from app.services.monte_carlo import (
    run_trade_order_mc, run_bootstrap_mc, monte_carlo_to_dict,
)
from app.services.audit import (
    InstrumentSpec, AuditedTrade, calculate_drawdown,
    verify_equity_curve, cost_decomposition, verify_risk_allocation,
)
from app.services.research_registry import StrategyEntry, StrategyRegistry
from app.services.ssrn_candidates import (
    CANDIDATE, register_candidate, create_volatility_conditioned_orb_candidate,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
US30_CSV = PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv"
REPORTS_DIR = Path(__file__).resolve().parent / "reports" / "ssrn"
STRATEGY_ID = "ssrn_orb_us30_v1"
RISK_PCT = 1.0
INITIAL_EQUITY = 10000.0


def _audit_trade_dicts(trades):
    """Convert runner trade dicts to AuditedTrade and verify independently."""
    audited, errors, equity = [], [], INITIAL_EQUITY
    for i, t in enumerate(trades):
        sd, pv = t["stop_distance"], t["point_value"]
        intended = t["intended_risk_usd"]
        raw = intended / (sd * pv) if sd and pv and sd > 0 else 0.0
        equity += t["net_pnl_usd"]
        audited.append(AuditedTrade(
            trade_id=i,
            signal_timestamp=t["signal_timestamp"],
            entry_timestamp=t["entry_timestamp"],
            exit_timestamp=t["exit_timestamp"],
            direction=t["direction"],
            signal_entry=t["entry_price"],  # filled-at-open; signal entry not persisted
            filled_entry=t["entry_price"],
            stop_loss=t["stop_loss"],
            take_profit=t.get("take_profit"),
            exit_price=t["exit_price"],
            exit_reason=t["exit_reason"],
            equity_at_entry=t["equity_at_entry"],
            stop_distance_price=sd,
            atr_value=t["atr_value"],
            configured_risk_pct=RISK_PCT,
            intended_dollar_risk=intended,
            raw_size=raw,
            rounded_size=t["size"],
            actual_stop_risk_dollars=t["actual_risk_usd"],
            actual_risk_pct=t["risk_pct_of_equity"],
            spread_cost=t["spread_cost"],
            slippage_cost=t["slippage_cost"],
            commission_cost=t["commission_cost"],
            financing_cost=0.0,
            gross_pnl=t["gross_pnl_usd"],
            net_pnl=t["net_pnl_usd"],
            equity_after_exit=equity,
        ))
        # No double-counting: gross == net + all costs, exactly once per trade.
        recomputed = (t["gross_pnl_usd"] - t["spread_cost"] - t["slippage_cost"]
                      - t["commission_cost"])
        if abs(recomputed - t["net_pnl_usd"]) > 0.01:
            errors.append(f"trade {i}: gross-net-cost mismatch "
                          f"({recomputed:.4f} vs {t['net_pnl_usd']:.4f})")
    return audited, errors


def full_audit(trades, runner_max_dd):
    """Independent audit of a trade list. Returns (report, audited_trades)."""
    spec = InstrumentSpec.us30()
    audited, errors = _audit_trade_dicts(trades)
    eq = verify_equity_curve(audited, INITIAL_EQUITY)
    risk = verify_risk_allocation(audited, tolerance=0.05, lot_step=0.01)
    costs = cost_decomposition(audited)
    ind_dd, _ = calculate_drawdown([t.net_pnl for t in audited], INITIAL_EQUITY)
    # Overlap: single-position engine must produce non-overlapping intervals.
    overlaps, prev_exit = 0, None
    for t in audited:
        if prev_exit is not None and t.entry_timestamp <= prev_exit:
            overlaps += 1
        if t.exit_timestamp is not None:
            prev_exit = t.exit_timestamp
    # Lookahead: entry must be strictly after signal (entry fills next bar).
    lookahead = sum(1 for t in audited if t.entry_timestamp <= t.signal_timestamp)
    dd_match = abs(ind_dd - runner_max_dd) <= 0.05
    passed = (eq["verified"] and risk["verified"] and not errors
              and overlaps == 0 and lookahead == 0 and dd_match)
    return {
        "instrument_spec": spec.describe(),
        "n_trades": len(audited),
        "equity_verification": eq,
        "risk_allocation": risk,
        "cost_decomposition": costs,
        "independent_max_drawdown_pct": ind_dd,
        "runner_max_drawdown_pct": round(runner_max_dd, 4),
        "drawdown_match": dd_match,
        "overlapping_positions": overlaps,
        "lookahead_violations": lookahead,
        "accounting_errors": errors,
        "passed": passed,
    }, audited
def load_us30():
    df = pd.read_csv(
        "/Users/firdab/Desktop/flow-hub/data/dukascopy/US30_1h.csv",
        parse_dates=["timestamp"], index_col="timestamp",
    )
    df = df.sort_index()
    df = df[~df.index.duplicated(keep="first")]
    df = df.rename(columns=str.lower)
    return df[["open", "high", "low", "close", "volume"]]


def load_us30_csv():
    df = pd.read_csv(US30_CSV, index_col=0, parse_dates=True)
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna()


class OrbRunConfig:
    """Flat config namespace built from the registered candidate's rules."""

    def __init__(self, er, xr, tr):
        self.orb_minutes = int(er["orb_minutes"])
        self.session_start_utc = str(er["session_start_utc"])
        # prepare_data("orb") uses this alias for the same session anchor.
        self.orb_session_start_utc = self.session_start_utc
        self.atr_period = 14
        self.atr_stop_mult = float(xr["stop_loss_atr_multiple"])
        self.r_multiple = float(xr["take_profit_r_multiple"])
        self.entry_mode = str(er["entry_mode"])
        self.direction = str(er["direction"])
        self.vol_filter = str(er["vol_filter"])
        self.vol_lookback = int(er["vol_lookback"])
        self.vol_low_pct = float(er["vol_low_pct"])
        self.vol_high_pct = float(er["vol_high_pct"])
        self.warmup_bars = max(self.orb_minutes + 20, self.atr_period + 10, 50)
        self.time_exit_bars = int(tr["max_holding_bars"])
        self.same_candle_tp_sl_rule = "lost"  # conservative: stop wins ambiguity

    def params(self):
        return {k: v for k, v in vars(self).items() if not k.startswith("_")}


def build_config(candidate):
    tr = candidate.trading_rules
    return OrbRunConfig(tr.entry_rules, tr.exit_rules, tr.time_exit_rules)


def run_backtest(df, cfg, scenario="base", risk_pct=RISK_PCT, use_realistic_costs=True):
    symbol = "US30_BROKER_REALISTIC" if use_realistic_costs else "US30"
    cm = get_cost_model(symbol, scenario=scenario)
    sizer = PositionSizer(point_value=cm.profile.point_value,
                          risk_per_trade_percent=risk_pct)
    return run_strategy_backtest(
        df, generate_orb_signal, cfg, "US30",
        initial_equity=INITIAL_EQUITY, cost_model=cm, sizer=sizer,
        cost_efficiency_threshold=0.5, segment_name=scenario,
    )


def main():
    """Gated SSRN ORB pipeline: registry -> data -> smoke -> dev -> audit."""
    print("=" * 70)
    print("RESEARCH-ONLY | No live execution | Realistic broker costs as default")
    print("Cost profile: US30_BROKER_REALISTIC (spread 1.0pts, slippage 0.3pts/side)")
    print("=" * 70)
    print("SSRN CANDIDATE 1: Volatility-Conditioned ORB (Zarattini & Aziz, 2023)")
    print("=" * 70)

    # 1. Registry
    reg = register_candidate(CANDIDATE)
    entry = reg.get(CANDIDATE.strategy_id)
    print(f"[1] Registered {entry.strategy_id} v{entry.version} status={entry.status}")

    # 2. Data + split
    df = load_us30()
    sr = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)
    print(f"[2] Data: {len(df)} bars  IS={len(sr.development)} "
          f"VAL={len(sr.validation)} HO={len(sr.holdout)}")

    # 3. Smoke test (first 400 bars)
    cfg = build_config(CANDIDATE)
    smoke_df = prepare_data(df.iloc[:400], "orb", cfg)
    smoke = run_backtest(smoke_df, cfg)
    print(f"[3] Smoke: {smoke.n_trades} trades, "
          f"net={smoke.net_pnl:.0f}, dd={smoke.max_drawdown_pct:.1f}%")
    reg.update_status(CANDIDATE.strategy_id, "smoke_tested", "smoke test on 400-bar sample")

    # 4. Development backtest (in-sample)
    dev_df = prepare_data(sr.development, "orb", cfg)
    dev = run_backtest(dev_df, cfg)
    print(f"[4] Dev: {dev.n_trades} trades, gross={dev.gross_pnl:.0f} "
          f"net={dev.net_pnl:.0f} pf={dev.profit_factor} "
          f"dd={dev.max_drawdown_pct:.1f}%")

    # 5. Full audit
    report, audited = full_audit(dev.trades, dev.max_drawdown_pct)
    print(f"[5] Audit passed={report['passed']}  "
          f"dd_ind={report['independent_max_drawdown_pct']:.1f}% "
          f"risk_ok={report['risk_allocation']['verified']}  "
          f"errors={report['accounting_errors'][:2]}")
    if not report["passed"]:
        print("    AUDIT FAILED -> candidate rejected")
        reg.update_status(CANDIDATE.strategy_id, "rejected", "audit failure")
        return

    # 6. Registry -> development_tested
    reg.update_status(CANDIDATE.strategy_id, "development_tested",
                      "audit passed on in-sample")
    print("[6] Status -> development_tested")

    # 7. Persist artifacts
    out = Path("reports/audit_artifacts") / CANDIDATE.strategy_id
    out.mkdir(parents=True, exist_ok=True)
    (out / "audit_report.json").write_text(json.dumps(report, indent=2, default=str))
    dev_summary = {
        "segment": dev.segment, "initial_equity": dev.initial_equity,
        "final_equity": dev.final_equity, "gross_pnl": dev.gross_pnl,
        "net_pnl": dev.net_pnl, "total_fees": dev.total_fees,
        "spread_cost": dev.spread_cost, "slippage_cost": dev.slippage_cost,
        "commission_cost": dev.commission_cost, "financing_cost": dev.financing_cost,
        "n_trades": dev.n_trades, "n_won": dev.n_won, "n_lost": dev.n_lost,
        "win_rate": dev.win_rate, "profit_factor": dev.profit_factor,
        "expectancy": dev.expectancy, "max_drawdown_pct": dev.max_drawdown_pct,
        "avg_holding_bars": dev.avg_holding_bars,
        "long_trades": dev.long_trades, "short_trades": getattr(dev, "short_trades", None),
        "data_split": {
            "dev_range": sr.dev_range, "val_range": sr.val_range,
            "holdout_range": sr.holdout_range,
            "sufficient_for_validation": sr.sufficient_for_validation,
            "warnings": list(sr.warnings),
        },
        "config": cfg.params(),
        "strategy_id": CANDIDATE.strategy_id,
        "version": CANDIDATE.version,
        "source": CANDIDATE.source_thesis.source,
        "research_only": True,
    }
    (out / "dev_metrics.json").write_text(json.dumps(dev_summary, indent=2, default=str))
    (out / "trade_log.csv").write_text(pd.DataFrame(dev.trades).to_csv(index=False))
    print(f"[7] Artifacts -> {out}")


        # 8. Cost stress: apply stress multipliers to REALISTIC broker cost profile
    # This tests whether the strategy survives realistic costs under stress conditions.
    stress = {}
    for scenario in ("stress_25", "stress_50", "severe"):
        r = run_backtest(dev_df, cfg, scenario=scenario, use_realistic_costs=True)
        stress[scenario] = {
            "net_pnl": round(r.net_pnl, 2),
            "expectancy": round(r.expectancy, 4),
            "profit_factor": r.profit_factor,
            "max_drawdown_pct": round(r.max_drawdown_pct, 2),
            "n_trades": r.n_trades,
        }
        print(f"[8] {scenario}: net={r.net_pnl:.0f} pf={r.profit_factor} "
              f"dd={r.max_drawdown_pct:.1f}%")
    (out / "cost_stress.json").write_text(json.dumps(stress, indent=2))

    # 9. Walk-forward: development window re-split into chronological
    # evaluation windows (unfitted strategy -> pure out-of-sample segments).
    wf = split_chronological(sr.development, dev_ratio=0.75, val_ratio=0.25,
                             holdout_ratio=0.0)
    wf_results = []
    for name, seg in (("wf_1", wf.development), ("wf_2", wf.validation)):
        wdf = prepare_data(seg, "orb", cfg)
        wr = run_backtest(wdf, cfg)
        wf_results.append({
            "window": name, "bars": len(wdf), "n_trades": wr.n_trades,
            "net_pnl": round(wr.net_pnl, 2), "expectancy": round(wr.expectancy, 4),
            "profit_factor": wr.profit_factor,
            "max_drawdown_pct": round(wr.max_drawdown_pct, 2),
        })
        print(f"[9] {name}: bars={len(wdf)} trades={wr.n_trades} "
              f"net={wr.net_pnl:.0f} pf={wr.profit_factor}")
    all_wt = [t for name, seg in (("wf_1", wf.development), ("wf_2", wf.validation))
              for t in run_backtest(prepare_data(seg, "orb", cfg), cfg).trades]
    pooled_pf = None
    if all_wt:
        gp = sum(t["gross_pnl_usd"] for t in all_wt)
        losses = sum(t["gross_pnl_usd"] for t in all_wt if t["gross_pnl_usd"] < 0)
        pooled_pf = round(gp / abs(losses), 4) if losses else None
    (out / "walk_forward.json").write_text(json.dumps(
        {"windows": wf_results, "pooled_profit_factor": pooled_pf,
         "note": "unfitted strategy: windows are pure evaluation segments"},
        indent=2))

    # 10. Holdout (untouched until now; configuration frozen since step 1)
    hdf = prepare_data(sr.holdout, "orb", cfg)
    hres = run_backtest(hdf, cfg)
    holdout = {
        "bars": len(hdf), "n_trades": hres.n_trades,
        "net_pnl": round(hres.net_pnl, 2), "expectancy": round(hres.expectancy, 4),
        "profit_factor": hres.profit_factor,
        "max_drawdown_pct": round(hres.max_drawdown_pct, 2),
        "range": sr.holdout_range,
    }
    print(f"[10] Holdout: trades={hres.n_trades} net={hres.net_pnl:.0f} "
          f"pf={hres.profit_factor} dd={hres.max_drawdown_pct:.1f}%")
    (out / "holdout.json").write_text(json.dumps(holdout, indent=2))

    # 11. Monte Carlo (deterministic seed) on development trades
    mc = run_bootstrap_mc(dev.trades, initial_equity=INITIAL_EQUITY,
                          n_simulations=5000, seed=42, drawdown_limit_percent=25.0)
    mc_summary = {
        "method": mc.method, "n_simulations": mc.n_simulations, "seed": mc.seed,
        "median_terminal_equity": round(mc.median_terminal_equity, 2),
        "p05_terminal_equity": round(mc.p05_terminal_equity, 2),
        "p95_terminal_equity": round(mc.p95_terminal_equity, 2),
        "median_max_drawdown_pct": round(mc.median_max_drawdown * 100, 2),
        "p95_max_drawdown_pct": round(mc.p95_max_drawdown * 100, 2),
        "p95_losing_streak": mc.p95_losing_streak,
        "prob_negative_terminal": round(mc.prob_negative_terminal, 4),
    }
    print(f"[11] MC: median_term={mc_summary['median_terminal_equity']:.0f} "
          f"p95_dd={mc_summary['p95_max_drawdown_pct']:.1f}% "
          f"P(neg)={mc_summary['prob_negative_terminal']:.3f}")
    (out / "monte_carlo.json").write_text(json.dumps(mc_summary, indent=2))

    # 12. Final status: explicit gate, never auto paper-ready.
    final_status, reason = assign_final_status(dev, stress, wf_results, holdout, mc)
    reg.update_status(CANDIDATE.strategy_id, final_status, reason)
    (out / "final_status.json").write_text(json.dumps({
        "strategy_id": CANDIDATE.strategy_id,
        "final_status": final_status,
        "reason": reason,
        "research_only": True,
        "live_execution_enabled": False,
    }, indent=2))
    # Record failed candidates in the rejected-strategy catalogue (never delete
    # failed results). Idempotent: skip if the strategy_id is already present.
    if final_status.startswith("FAIL_") or final_status == "INSUFFICIENT_DATA":
        cat_path = Path("reports/rejected_catalogue.json")
        catalogue = json.loads(cat_path.read_text()) if cat_path.exists() else []
        if not any(e.get("strategy_id") == CANDIDATE.strategy_id for e in catalogue):
            catalogue.append({
                "strategy_id": CANDIDATE.strategy_id,
                "strategy_name": CANDIDATE.source_thesis.title,
                "family": "ssrn_" + CANDIDATE.source_thesis.market.lower().replace(" ", "_"),
                "instrument": CANDIDATE.adaptation.original_market,
                "timeframe": CANDIDATE.adaptation.timeframe_mapping,
                "status": "rejected",
                "failure_code": final_status,
                "failure_reasons": [reason],
                "audit_summary": {
                    "dev_profit_factor": dev.profit_factor,
                    "dev_max_drawdown_pct": round(dev.max_drawdown_pct, 2),
                    "dev_net_pnl": round(dev.net_pnl, 2),
                    "holdout_net_pnl": holdout.get("net_pnl") if holdout else None,
                    "mc_prob_negative": (mc_summary or {}).get("prob_negative_terminal"),
                },
                "rejected_at": datetime.now(timezone.utc).isoformat(),
                "notes": "SSRN-derived candidate; full audit artifacts preserved.",
            })
            cat_path.write_text(json.dumps(catalogue, indent=2))
            print(f"[12] Rejection recorded in {cat_path}")
    print(f"[12] FINAL STATUS: {final_status} -- {reason}")


def assign_final_status(dev, stress, wf_results, holdout, mc):
    """Explicit decision gate. No auto-approval to paper_ready."""
    if dev.n_trades < 30:
        return "INSUFFICIENT_TRADES", f"only {dev.n_trades} development trades"
    if dev.expectancy <= 0:
        return "FAIL_COSTS", "negative net expectancy in development"
    if stress["severe"]["expectancy"] <= 0:
        return "FAIL_ROBUSTNESS", "expectancy does not survive severe cost stress"
    net_pfs = [w["profit_factor"] for w in wf_results if w["n_trades"] > 0]
    if net_pfs and max(net_pfs) < 1.0:
        return "FAIL_ROBUSTNESS", "all walk-forward windows unprofitable"
    if holdout["n_trades"] >= 10 and holdout["expectancy"] <= 0:
        return "FAIL_HOLDOUT", "negative expectancy on untouched holdout"
    if mc["prob_negative_terminal"] > 0.5:
        return "FAIL_MONTE_CARLO", (
            f"P(negative terminal)={mc['prob_negative_terminal']}")
    return "PASS_WITH_LIMITATIONS", (
        "positive expectancy with audit passed; not paper_ready pending "
        "review of limitations")


if __name__ == "__main__":
    main()

