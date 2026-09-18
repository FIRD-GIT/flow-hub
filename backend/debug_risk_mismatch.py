"""Debug risk-allocation mismatches for the SSRN ORB candidate."""
import numpy as np

from run_ssrn_orb_candidate import (
    load_us30, build_config, run_backtest, full_audit, CANDIDATE,
)
from app.services.strategy_data import prepare_data
from app.services.data_splitter import split_chronological

df = load_us30()
sr = split_chronological(df, dev_ratio=0.6, val_ratio=0.2, holdout_ratio=0.2)
cfg = build_config(CANDIDATE)
dev = run_backtest(prepare_data(sr.development, "orb", cfg), cfg)
report, audited = full_audit(dev.trades, dev.max_drawdown_pct)

ratios = [t.actual_stop_risk_dollars / (t.equity_at_entry * t.configured_risk_pct / 100)
          for t in audited if t.equity_at_entry > 0]
r = np.array(ratios)
print("ratio stats: min %.3f p5 %.3f median %.3f p95 %.3f max %.3f"
      % (r.min(), np.percentile(r, 5), np.median(r), np.percentile(r, 95), r.max()))

bad = [t for t in audited if t.equity_at_entry > 0
       and abs(t.actual_stop_risk_dollars / (t.equity_at_entry * t.configured_risk_pct / 100) - 1) > 0.05]
print(f"mismatches: {len(bad)} / {len(audited)}")
for t in bad[:8]:
    print(f"id={t.trade_id} eq={t.equity_at_entry:.2f} actual={t.actual_stop_risk_dollars:.2f} "
          f"sd={t.stop_distance_price:.2f} size={t.rounded_size} raw={t.raw_size:.4f} "
          f"ratio={t.actual_stop_risk_dollars / (t.equity_at_entry * t.configured_risk_pct / 100):.3f}")
