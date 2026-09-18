# Paper Trading Journal - atr_breakout (US30 1h)

## Strategy Configuration
- **Symbol**: US30 (Dow Jones CFD)
- **Timeframe**: 1h
- **Strategy**: atr_breakout
- **ATR Period**: 14
- **Stop Loss**: 2.0 × ATR
- **Take Profit**: 2.0 × Risk
- **Trend Filter**: EMA 50
- **Risk per Trade**: 1.0% of equity
- **Cost Scenario**: base (spread=1.0pt, slippage=0.3pt/side)
- **Initial Equity**: $10,000

## Expected Metrics (from backtest)
| Segment | Trades | Win Rate | P&L | Profit Factor | Max DD |
|---------|--------|----------|-----|---------------|--------|
| Dev     | 145    | 31.7%    | -$1,463 | 0.85 | 19.9% |
| Val     | 51     | 27.5%    | -$1,004 | 0.74 | 12.4% |
| Holdout | 54     | 38.9%    | +$2,057 | 1.54 | 7.9% |

## Daily Trading Log

| Date | Time (UTC) | Signal | Entry | SL | TP | Size | Exit | P&L | Notes |
|------|------------|--------|-------|----|----|------|------|-----|-------|
|      |            |        |       |    |    |      |      |     |       |
|      |            |        |       |    |    |      |      |     |       |
|      |            |        |       |    |    |      |      |     |       |

## Weekly Summary

| Week | Trades | Wins | Losses | WR% | Net P&L | Cumulative Equity | Max DD | Notes |
|------|--------|------|--------|-----|---------|-------------------|--------|-------|
|      |        |      |        |     |         |                   |        |       |
|      |        |      |        |     |         |                   |        |       |

## Key Observations

1. **Win Rate**: Backtest shows ~31-39% WR. Expect similar in paper trading.
2. **Risk/Reward**: 2R target means winners should be ~2× losers.
3. **Holding Time**: Average ~15 bars (15 hours for 1h timeframe).
4. **Trend Filter**: Only trades when price is above/below EMA 50.
5. **Cost Sensitivity**: Stress tests show resilience to +25% and +50% cost increases.

## Stop Conditions
- Stop paper trading if equity drops below $8,000 (20% drawdown)
- Stop if win rate drops below 25% for 20 consecutive trades
- Stop if profit factor drops below 0.8 for 30 consecutive trades

## Notes
- Record any deviations from backtest parameters
- Note market conditions (trending, ranging, volatile)
- Track slippage vs. backtest assumptions
- Monitor overnight financing costs