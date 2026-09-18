# ATR Breakout Strategy Validation Report

## Executive Summary

The ATR Breakout strategy was rigorously tested on unseen data (validation + holdout) to determine whether it has real market edge or is overfit.

### Key Finding: SEVERE OVERFITTING CONFIRMED

The strategy that performed best on the development set fails completely on unseen data. The only configuration with positive holdout performance has terrible validation performance, indicating the apparent edge is not robust.

## 1. Data and Methodology

- Instrument: US30 (Dukascopy 1H data)
- Data span: 2013-2026 (~72,704 bars)
- Split: 60% development / 20% validation / 20% holdout
- Backtest: Walk-forward validation with chronological splits
- Cost model: US30 default profile (spread 1.0, slippage 0.3, financing 2.5 bps)
- Sizing: 1% risk per trade, ATR-adjusted stop distance

## 2. Top 3 Configurations on Unseen Data

| Config | Holdout Net | Holdout PF | Validation Net | Validation PF |
|--------|-------------|------------|----------------|---------------|
| (40, 0.3, 2.0, 2.5, 0) | +$1,346 | 1.05 | -$730 | 0.96 |
| (60, 0.5, 2.5, 3.0, 50) | -$3,206 | 0.72 | -$1,258 | 0.88 |
| (80, 0.5, 3.0, 3.0, 50) | -$1,708 | 0.81 | -$1,605 | 0.81 |

## 3. Expanded Grid - Best Holdout Performers

| Config | Dev Net | Dev PF | Val Net | Val PF | Holdout Net | Holdout PF |
|--------|---------|--------|---------|--------|-------------|------------|
| (40, 0.2, 2.5, 2.5, 0) | -$3,421 | 0.93 | -$2,708 | 0.85 | +$6,679 | 1.20 |
| (40, 0.2, 3.0, 3.0, 0) | -$3,533 | 0.89 | -$2,166 | 0.81 | +$1,699 | 1.09 |
| (50, 0.3, 2.0, 2.5, 0) | -$3,299 | 0.94 | +$906 | 1.05 | -$1,239 | 0.94 |

No configuration generalizes across all three periods. This is classic overfitting.

## 4. Cost Scenario Analysis

The top 3 configurations were re-tested under different cost assumptions (10%, 25%, 50% increases).

### Config (40, 0.2, 2.5, 2.5, 0) — Best Holdout Performer

| Cost Scenario | Holdout Net | Holdout PF | Validation Net | Validation PF |
|---------------|-------------|------------|----------------|---------------|
| Base | +$6,679 | 1.20 | -$2,708 | 0.85 |
| Stress 25 (+10%) | +$6,563 | 1.20 | -$2,735 | 0.85 |
| Stress 50 (+25%) | +$6,476 | 1.20 | -$2,755 | 0.85 |
| Severe (+50%) | +$6,384 | 1.19 | -$2,814 | 0.84 |

### Config (40, 0.2, 3.0, 3.0, 0) — Second Best Holdout

| Cost Scenario | Holdout Net | Holdout PF | Validation Net | Validation PF |
|---------------|-------------|------------|----------------|---------------|
| Base | +$1,699 | 1.09 | -$2,166 | 0.81 |
| Stress 25 (+10%) | +$1,686 | 1.09 | -$2,172 | 0.81 |
| Stress 50 (+25%) | +$1,677 | 1.09 | -$2,192 | 0.81 |
| Severe (+50%) | +$1,647 | 1.09 | -$2,286 | 0.80 |

### Config (50, 0.3, 2.0, 2.5, 0) — Best Validation Performer

| Cost Scenario | Holdout Net | Holdout PF | Validation Net | Validation PF |
|---------------|-------------|------------|----------------|---------------|
| Base | -$1,239 | 0.94 | +$906 | 1.05 |
| Stress 25 (+10%) | -$1,327 | 0.93 | +$863 | 1.05 |
| Stress 50 (+25%) | -$1,379 | 0.93 | +$783 | 1.04 |
| Severe (+50%) | -$1,333 | 0.93 | +$584 | 1.03 |

Key insight: Costs are NOT the root cause. The negative validation results persist across all cost levels. The problem is regime/structural mismatch.

## 5. XAUUSD Cross-Instrument Validation

| Config | Holdout Net | Holdout Trades | Validation Net | Validation Trades |
|--------|-------------|----------------|----------------|-------------------|
| (40, 0.3, 2.0, 2.5, 0) | $0 | 0 | -$323 | 3 |
| (60, 0.5, 2.5, 3.0, 50) | $0 | 0 | -$185 | 2 |
| (80, 0.5, 3.0, 3.0, 50) | -$31 | 1 | -$208 | 2 |

No viable configuration found on XAUUSD. Strategy is not portable across instruments.

## 6. Final Assessment

### Confirmed Findings

- **Overfitting is severe**: The development winner fails on validation and holdout
- **Marginal US30 edge only**: The only positive holdout config has PF = 1.05, too thin to trade reliably
- **No robust configuration**: No single config wins on dev + val + holdout simultaneously
- **No XAUUSD edge**: Strategy fails completely on XAUUSD
- **Costs are not the root cause**: Increasing costs does not fix validation/holdout failures

### Recommended Decision

**Do not deploy the ATR Breakout strategy as-is.**

The apparent edge is not robust enough for live trading. The strategy should be either:
1. Pivoted to alternative strategies (mean reversion, trend following, VWAP breakout)
2. Re-designed with regime filters and broader search space, followed by fresh train/val/holdout split

## 7. Next Steps

1. Test alternative strategies (mean reversion, trend following, VWAP breakout)
2. Add regime filters (ADX > 25, volume thresholds, volatility filters)
3. Expand parameter grid with finer resolution around promising regions
4. Run walk-forward optimization instead of static splits
5. Set up ongoing monitoring for performance degradation over time

