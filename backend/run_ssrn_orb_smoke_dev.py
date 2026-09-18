"""Smoke + development test for SSRN ORB candidate (research-only)."""
import json
import pandas as pd

from run_ssrn_orb_candidate import (load_us30, build_config, run_backtest,
                                    full_audit, INITIAL_EQUITY, RISK_PCT)
from app.services.ssrn_candidates import create_volatility_conditioned_orb_candidate


def main():
    df = load_us30()
    cand = create_volatility_conditioned_orb_candidate()
    cfg = build_config(cand)

    # ---- Smoke test: first 2000 bars ----
    smoke = df.iloc[:2000]
    res = run_backtest(smoke, cfg, scenario="base")
    trades = res.trades
    print(f"SMOKE: {len(trades)} trades on {len(smoke)} bars "
          f"({smoke.index[0]} .. {smoke.index[-1]})")
    if trades:
        print("  gross:", round(res.gross_pnl, 2), "net:", round(res.net_pnl, 2),
              "win rate:", round(res.win_rate, 1))
        rep, _ = full_audit(trades, res.max_drawdown_pct)
        print("  audit passed:", rep["passed"],
              "| equity:", rep["equity_verification"]["verified"],
              "| risk:", rep["risk_allocation"]["verified"],
              "| overlaps:", rep["overlapping_positions"],
              "| lookahead:", rep["lookahead_violations"],
              "| dd_match:", rep["drawdown_match"])

    # ---- Development backtest: full dataset, base scenario ----
    res = run_backtest(df, cfg, scenario="base")
    trades = res.trades
    rep, aud = full_audit(trades, res.max_drawdown_pct)

    summary = {
        "strategy_id": "ssrn_orb_us30_v1",
        "bars": len(df),
        "data_range": [str(df.index[0]), str(df.index[-1])],
        "n_trades": len(trades),
        "gross_pnl": round(res.gross_pnl, 2),
        "net_pnl": round(res.net_pnl, 2),
        "win_rate_pct": round(res.win_rate, 2),
        "profit_factor": round(res.profit_factor, 3) if res.profit_factor else None,
        "expectancy_per_trade": round(res.expectancy, 2),
        "max_drawdown_pct": round(res.max_drawdown_pct, 2),
        "long_trades": res.long_trades,
        "short_trades": res.short_trades,
        "rejected_by_cost": res.rejected_by_cost,
        "cost_decomposition": rep["cost_decomposition"],
        "audit": {k: v for k, v in rep.items() if k != "instrument_spec"},
    }
    print("\nDEV:", json.dumps(summary, indent=2, default=str)[:3000])

    # Persist artifacts (preserved, never deleted)
    import pathlib
    art_dir = pathlib.Path("reports/audit_artifacts/ssrn_orb_us30_v1")
    art_dir.mkdir(parents=True, exist_ok=True)
    with open(art_dir / "smoke_dev_report.json", "w") as f:
        json.dump(summary, f, indent=2, default=str)
    pd.DataFrame(trades).to_csv(art_dir / "trade_log_dev.csv", index=False)
    print("\nArtifacts written to", art_dir)


if __name__ == "__main__":
    main()
