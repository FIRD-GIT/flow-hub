"""Record the rejected strategy in the registry."""
from app.services.audit import RejectedStrategy, record_rejection

record_rejection(RejectedStrategy(
    strategy_id="multi_speed_trend_us30_1h_v1",
    strategy_name="Multi-Speed Volatility-Normalised Trend Following",
    family="multi_speed_trend",
    instrument="US30",
    timeframe="1h",
    status="rejected",
    failure_code="FAIL_RISK",
    failure_reasons=[
        "excessive maximum drawdown (87.37%)",
        "negative expectancy after costs (-$13.24/trade)",
        "cost drag (2202.7% of gross PnL)",
        "strategy failure confirmed by independent audit",
    ],
    audit_summary={
        "total_trades": 661,
        "win_rate": 28.4,
        "net_pnl": -8723.33,
        "gross_pnl": 414.87,
        "total_cost": 9138.20,
        "max_drawdown_pct": 87.37,
        "profit_factor": 0.914,
        "avg_win": 57.30,
        "avg_loss": -41.22,
        "payoff_ratio": 1.39,
        "avg_stop_distance": 26.3,
        "exit_sl_pct": 77.8,
        "exit_tp_pct": 22.2,
    },
    notes="Strategy rejected after comprehensive drawdown audit. Point value $5/pt confirmed. Sizing verified correct. Equity curve verified. Drawdown is genuine, not a calculation bug.",
))

print("Rejection recorded successfully")
