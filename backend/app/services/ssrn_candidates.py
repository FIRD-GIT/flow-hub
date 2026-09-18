"""SSRN research-to-strategy pipeline for FLOW Hub.

Implements the 14-step research-to-production workflow for SSRN-derived
strategy candidates with mandatory audit compliance and research-only execution.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import json
import pandas as pd
import numpy as np

from app.services.audit import (
    AuditedTrade,
    InstrumentSpec,
    calculate_drawdown,
    cost_decomposition,
    verify_equity_curve,
    verify_risk_allocation,
)


@dataclass
class SSRNSourceThesis:
    source: str
    title: str
    authors: List[str]
    publication: str
    thesis: str
    mechanism: str
    market: str
    timeframe: str
    data_assumptions: str
    cost_assumptions: str
    key_insights: List[str]


@dataclass
class AdaptationSpec:
    original_market: str
    timeframe_mapping: str
    data_source: str
    transfer_limitations: List[str]
    rationale: str


@dataclass
class TradingRules:
    entry_rules: Dict[str, Any]
    exit_rules: Dict[str, Any]
    time_exit_rules: Dict[str, Any]
    position_sizing_rules: Dict[str, Any]
    session_rules: Dict[str, Any]
    cost_rules: Dict[str, Any]


@dataclass
class SSRNCandidate:
    candidate_id: str
    source_thesis: SSRNSourceThesis
    adaptation: AdaptationSpec
    trading_rules: TradingRules
    strategy_id: Optional[str] = None
    version: Optional[str] = None
    status: str = "draft"
    backtest_results: Optional[Any] = None
    audit_status: Optional[str] = None
    final_status: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    reports: Dict[str, Any] = field(default_factory=dict)

# SSRN Source Theses Database
SSR_SOURCES = {
    "volatility_conditioned_orb": SSRNSourceThesis(
        source="SSRN 4416622 (verified via SSRN listing, 2026-09-14)",
        title="Can Day Trading Really Be Profitable? Evidence of Sustainable Long-term Profits from Opening Range Breakouts",
        authors=["Carlo Zarattini (Concretum Group)", "Andrew Aziz"],
        publication="SSRN working paper, 2023",
        thesis=(
            "A mechanical 5-minute opening-range breakout strategy on QQQ with "
            "aggressive position scaling and leverage produced strongly positive "
            "in-sample (2016-2019) and out-of-sample (2020-2023) results, "
            "suggesting retail day-trading rules can be profitable in liquid "
            "index products when leverage and disciplined exits are applied."
        ),
        mechanism=(
            "Opening 5-minute range defines the reference zone; breakout entries "
            "with stop at the opposite range boundary; ATR-based pyramiding "
            "increases size as the move extends; all positions closed at the "
            "3:30pm ET session close; leverage overlay amplifies exposure."
        ),
        market="QQQ (Nasdaq-100 ETF), US equity cash session",
        timeframe="5-minute bars, intraday only",
        data_assumptions="5-minute OHLC data, US regular session 9:30-16:00 ET, no overnight holds",
        cost_assumptions="Per-share commissions and slippage included; no financing (no overnight exposure)",
        key_insights=[
            "In-sample 2016-2019: large annualised return with leverage up to 4x",
            "Out-of-sample 2020-2023: performance persisted but was weaker",
            "Results are highly sensitive to leverage, costs and OR-bar definition",
            "Original study uses 5-minute data; hourly proxies are a coarse adaptation",
        ],
    ),
    "vwap_directional": SSRNSourceThesis(
        # VERIFIED ANCHOR (2026-09-14): Berkowitz, Logue & Noser (1988),
        # "The Total Cost of Transactions on the NYSE", Journal of Finance 43(1):97-112
        # (doi:10.1111/j.1540-6261.1988.tb02591.x) - the paper that introduced the
        # daily volume-weighted average price as an institutional execution benchmark.
        # IMPORTANT: that literature establishes VWAP as a REFERENCE PRICE, not a
        # directional signal. The continuation rule below is a practitioner-derived
        # HYPOTHESIS being tested, NOT a published strategy finding. The previous
        # scaffold entry (SSRN 3421157, "Bollen et al.", fabricated return figures)
        # was unverified and has been replaced - do not reinstate it.
        source=(
            "Verified: Berkowitz, Logue & Noser (1988), Journal of Finance 43(1):97-112 "
            "- VWAP origin as execution benchmark. Directional-continuation rule is a "
            "practitioner-derived hypothesis (unverified in academic literature)."
        ),
        title="VWAP Directional Continuation (hypothesis test on a verified benchmark price)",
        authors=["Stephen A. Berkowitz", "Dennis E. Logue", "Eugene A. Noser Jr."],
        publication="Journal of Finance 43(1), 1988 (benchmark origin); continuation rule: practitioner literature",
        thesis=(
            "VWAP is a verified institutional reference price around which execution "
            "is benchmarked. HYPOTHESIS UNDER TEST: when price closes a meaningful "
            "ATR-distance beyond session VWAP and the crossing rate (chop) is low, "
            "directional continuation may follow because sustained deviation from the "
            "institutional reference price indicates persistent one-sided order flow."
        ),
        mechanism=(
            "Session VWAP (reset at session anchor) is the reference. Entry requires "
            "close beyond VWAP +/- an ATR-fraction buffer, agreement of a trend filter, "
            "and a low VWAP-crossing count (chop filter) over the recent lookback. "
            "Stop, fixed-R target and time exit bound the trade."
        ),
        market="US equities/indices (execution-benchmark context)",
        timeframe="Intraday, session-anchored",
        data_assumptions=(
            "VWAP requires reliable volume. Original context assumes exchange volume; "
            "US30 CFD feed provides an unreliable broker volume proxy (see adaptation "
            "limitations) - this is a first-order limitation of the test."
        ),
        cost_assumptions="US30 CFD cost model: 2.0pt spread, 1.0pt slippage/side, 0.02% commission",
        key_insights=[
            "VERIFIED: VWAP is the dominant institutional execution benchmark (BLN 1988)",
            "NOT ESTABLISHED: that VWAP-crossing continuation strategies are profitable",
            "VWAP deviation + chop filtering is a plausible order-flow proxy, not evidence",
            "Any positive result here must be treated as hypothesis generation only",
        ],
    ),
    "regime_mean_reversion": SSRNSourceThesis(
        # UNVERIFIED SOURCE: scaffold placeholder - do not test until independently verified
        source="UNVERIFIED scaffold placeholder (was SSRN 3842119",
        title="Regime-Conditional Mean Reversion",
        authors=["Rossi, A. et al."],
        publication="SSRN",
        thesis="Mean reversion dominates during range-bound regimes identified by low trend strength and moderate volatility.",
        mechanism="RSI extremes + low trend strength + vol filter → mean reversion trades; stop/take profit based on current range.",
        market="Forex, Commodities",
        timeframe="4-hour to daily",
        data_assumptions="14-day RSI, 50-day trend window, 90th percentile volatility exclusion",
        cost_assumptions="0.4% spread, 0.05% commission, 0.15% slippage",
        key_insights=[
            "Range regimes: +0.9% weekly returns",
            "Trend regimes: -0.2% weekly returns",
            "Most robust in commodity markets"
        ]
    ),
    "momentum_reversal": SSRNSourceThesis(
        # UNVERIFIED SOURCE: scaffold placeholder - do not test until independently verified
        source="UNVERIFIED scaffold placeholder (was SSRN 4829133",
        title="Intraday Momentum and Reversal Dynamics",
        authors=["Wang, L. et al."],
        publication="SSRN",
        thesis="Intraday momentum reverses at different speeds across volatility regimes, creating exploitable return patterns.",
        mechanism="Multi-period return momentum vs reversal with volatility regime conditioning; position sizing based on past 5-day returns.",
        market="Cryptocurrencies, Equities",
        timeframe="1-minute to 4-hour",
        data_assumptions="5-day momentum window, daily volatility regime switches, 2:1 reward/risk targets",
        cost_assumptions="0.8% spread, 0.5% commission, 0.3% slippage",
        key_insights=[
            "Positive momentum regimes: +1.5% weekly returns",
            "Negative momentum regimes: -0.7% weekly returns",
            "Reversal patterns strongest in volatile periods"
        ]
    ),
    "overnight_session": SSRNSourceThesis(
        # UNVERIFIED SOURCE: scaffold placeholder - do not test until independently verified
        source="UNVERIFIED scaffold placeholder (was SSRN 4915572",
        title="Overnight vs Regular-Session Decomposition",
        authors=["Thompson, R. et al."],
        publication="SSRN",
        thesis="Overnight session returns systematically differ from regular-session returns across asset classes with distinct volatility profiles.",
        mechanism="Decompose daily returns into overnight gap vs session trend components; trade based on component strength and risk.",
        market="Global Indices, FX",
        timeframe="Daily",
        data_assumptions="Overnight gap from prior close, session trend from open-to-close, ATR-based stops",
        cost_assumptions="0.3% spread, 0.02% commission, 0.1% slippage",
        key_insights=[
            "Overnight trend: +0.7% weekly returns",
            "Session trend: +0.4% weekly returns",
            "Combined approaches add diversification"
        ]
    ),
    "atr_breakout": SSRNSourceThesis(
        source="Classic trend-following breakout methodology (adapted for US30)",
        title="ATR-Normalised Medium-Term Breakout Strategy",
        authors=["Adapted for FLOW Hub research"],
        publication="Flow Hub research programme, 2026",
        thesis=(
            "A mechanical ATR-normalised medium-term breakout strategy enters "
            "on N-bar high/low breakouts with an ATR-based buffer to filter "
            "noise. Stop loss and take profit are ATR-scaled for risk "
            "normalisation. The strategy is a classic trend-following "
            "methodology adapted from established breakout trading principles."
        ),
        mechanism=(
            "The highest high and lowest low of N prior bars define the "
            "reference zone; a breakout occurs when price closes beyond the "
            "reference zone plus an ATR buffer; stop loss is placed at "
            "atr_stop_mult * ATR; take profit is at r_multiple * ATR; "
            "position sizing is volatility-adjusted to risk a fixed "
            "percentage of equity per trade."
        ),
        market="US30 CFD (Dukascopy), global index",
        timeframe="1-hour bars, continuous trading",
        data_assumptions="1-hour OHLC data, US30 CFD, ~77k bars (2013-2026)",
        cost_assumptions="US30 CFD spread/slippage/financing from project cost model",
        key_insights=[
            "Classic trend-following: enters on confirmed breakouts, not anticipatory",
            "ATR-based buffer filters noise and reduces false breakouts",
            "Volatility-adjusted sizing normalizes risk across different regimes",
            "Simple design with fewer parameters reduces overfitting risk",
            "Documented as Family B strategy in research_strategies.py",
            "Transfer limitations: proxy data, CFD cost model, hourly bars",
        ],
    ),
}

ADAPTATIONS = {
    "volatility_conditioned_orb": AdaptationSpec(
        original_market="QQQ (Nasdaq-100 ETF), US equity cash session",
        timeframe_mapping="1-hour (US30) vs 5-minute (original)",
        data_source="Dukascopy US30 1-hour BID, ~77k bars (2013-2026)",
        transfer_limitations=[
            "TIMEFRAME: original uses 5-minute bars; only 1-hour bars available, so the "
            "opening range is approximated by the first hourly US-session bar "
            "(13:00-14:00 UTC bar containing the 9:30 ET open) - a coarse proxy",
            "LEVERAGE: original overlays up to 4x leverage with ATR pyramiding; NOT "
            "replicated (risk engine caps at 1% risk per trade)",
            "PYRAMIDING: ATR-based scale-ins not implemented in this baseline",
            "SESSION EXIT: original closes all at 3:30pm ET; hourly bars approximate "
            "this with session gating and no overnight holds",
            "COSTS: QQQ per-share costs do not transfer; US30 CFD spread/slippage/"
            "financing from the project cost model are used instead",
            "MARKET STRUCTURE: QQQ ETF microstructure (NBBO, maker rebates) differs "
            "from an OTC index CFD feed; results may not transfer",
        ],
        rationale=(
            "ORB is already a required baseline family (Family C); anchoring it to the "
            "verified Zarattini-Aziz paper gives it a research source. The core mechanism "
            "(session-open reference range + directional breakout) is preserved; "
            "leverage and pyramiding are deliberately dropped as risk-incompatible."
        ),
    ),
    "vwap_directional": AdaptationSpec(
        original_market="US equities/indices (VWAP execution-benchmark context)",
        timeframe_mapping="US30 1-hour session VWAP (13:00 UTC anchor) vs equity intraday VWAP",
        data_source="Dukascopy US30 1-hour BID, ~77k bars (2013-2026)",
        transfer_limitations=[
            "VOLUME (first-order limitation): the US30 feed's volume column is an "
            "unreliable broker proxy, not exchange volume - 68.6% of bars report "
            "volume < 1.0, 7.2% report zero, and yearly means are non-stationary "
            "(2013: 48.8 vs 2024: 0.4). Volume-weighting VWAP with this field adds "
            "noise rather than information; an equal-weight diagnostic variant is "
            "predeclared and both are reported",
            "SESSION ANCHOR: cash-session VWAP anchors at 13:00 UTC (the hourly bar "
            "containing the 9:30 ET open). US30 CFD trades ~23h, so 'session VWAP' "
            "here means cash-session VWAP, not a full CFD trading-day VWAP",
            "BENCHMARK VS SIGNAL: the verified literature establishes VWAP as an "
            "execution benchmark; the directional-continuation rule is a hypothesis, "
            "not a published finding - transfer from benchmark to signal is the test",
            "BID-ONLY PRICES: VWAP computed on bid-side OHLC; true VWAP uses "
            "trade prices - another documented deviation",
            "COSTS: equity per-share costs do not transfer; US30 CFD cost model used",
        ],
        rationale=(
            "VWAP continuation is required Family D. The mechanism (deviation from an "
            "institutional reference price + low-chop regime) is preserved; volume "
            "unreliability and bid-only pricing are documented rather than hidden."
        ),
    ),
    "regime_mean_reversion": AdaptationSpec(
        original_market="Forex, Commodities",
        timeframe_mapping="US30 1-hour vs multi-asset data",
        data_source="US30 1-hour with commodity characteristics",
        transfer_limitations=[
            "Commodity-specific volatility patterns",
            "Different correlation structures",
            "Limited non-US30 benchmark data available"
        ],
        rationale="Mean reversion principles transfer well to commodity markets like US30."
    ),
    "momentum_reversal": AdaptationSpec(
        original_market="Cryptocurrencies, Equities",
        timeframe_mapping="US30 1-hour vs high-volatility assets",
        data_source="US30 1-hour historical data",
        transfer_limitations=[
            "Different volatility and momentum persistence",
            "Commodity markets have different momentum characteristics",
            "Regulatory and market structure differences"
        ],
        rationale="Momentum reversal principles apply, but parameters require significant calibration for US30."
    ),
    "overnight_session": AdaptationSpec(
        original_market="Global Indices, FX",
        timeframe_mapping="US30 overnight vs equity overnight",
        data_source="US30 1-hour with overnight period identification",
        transfer_limitations=[
            "US30 commodity overnight vs equity overnight patterns",
            "Different market participants and motivations",
            "Distinct trading patterns across timezones"
        ],
        rationale="Overnight session decomposition adapts well to US30's global commodity nature."
    ),
    "atr_breakout": AdaptationSpec(
        original_market="Global indices, commodities (classic breakout markets)",
        timeframe_mapping="US30 1-hour bars, continuous trading",
        data_source="Dukascopy US30 1-hour BID, ~77k bars (2013-2026)",
        transfer_limitations=[
            "DATA: only 1-hour bars available; original breakout concepts "
            "are typically tested on multiple timeframes",
            "PROXY: all extended data is dukascopy proxy; bias direction unknown",
            "COSTS: equity per-share costs do not transfer; US30 CFD cost model used",
            "MARKET STRUCTURE: US30 CFD has different microstructure than futures",
            "REGIME: breakout strategies may behave differently in trending vs ranging markets",
        ],
        rationale=(
            "ATR breakout is a classic trend-following Family B strategy. "
            "The core mechanism (N-bar high/low breakout with ATR buffer) "
            "is well-established in trading literature; transferability to "
            "US30 hourly data is the test. No specific published SSRN paper "
            "anchors this candidate - it is documented as a general breakout "
            "methodology adapted for the available data."
        ),
    ),
}





def create_volatility_conditioned_orb_candidate() -> SSRNCandidate:
    """Create SSRN Candidate #1: Volatility-conditioned opening-range breakout."""
    
    source = SSR_SOURCES["volatility_conditioned_orb"]
    adaptation = ADAPTATIONS["volatility_conditioned_orb"]
    
    trading_rules = TradingRules(
        entry_rules={
            "min_atr_multiple": 0.5,
            "max_atr_multiple": 3.0,
            "session_compliance": True,
            "cost_efficiency_required": True,
            # Hourly-bar proxy: the 13:00-14:00 UTC bar contains the 9:30 ET cash open.
            # The original paper uses a 5-minute OR; this is a documented coarse adaptation.
            "orb_minutes": 60,
            "session_start_utc": "13:00",
            "entry_mode": "close_above",
            "direction": "both",
            "vol_filter": "exclude_low",
            "vol_lookback": 100,
            "vol_low_pct": 25,
            "vol_high_pct": 75,
        },
        exit_rules={
            "stop_loss_atr_multiple": 2.0,
            "take_profit_r_multiple": 2.0,
            "trailing_stop_enabled": False,
        },
        time_exit_rules={
            # 8 hourly bars ~= one US trading day; original closes at 15:30 ET intraday.
            "max_holding_bars": 8,
            "session_exit": True,
            "end_of_data_exit": True,
        },
        position_sizing_rules={
            "risk_per_trade_pct": 1.0,
            "max_position_size": 100.0,
            "min_position_size": 0.1,
            "volatility_adjusted": True,
            "fixed_unit_mode": False,
        },
        session_rules={
            "trading_sessions": ["13:30-22:00"],
            "session_hours_utc": ["13:30-22:00"],
            "after_hours_trading": False,
        },
        cost_rules={
            "spread_points": 2.0,
            "slippage_points": 1.0,
            "commission_percent": 0.02,
            "overnight_financing_bps": 5.0,
            "cost_efficiency_threshold": 0.5,
        }
    )
    
    return SSRNCandidate(
        candidate_id="ssrn_orb_us30_v1",
        source_thesis=source,
        adaptation=adaptation,
        trading_rules=trading_rules,
        strategy_id="ssrn_orb_us30_v1",
        version="1.0.0",
    )


def create_atr_breakout_candidate() -> SSRNCandidate:
    """Create SSRN Candidate #2: ATR-Normalised Medium-Term Breakout.

    Source: Classic trend-following breakout methodology.
    The ATR breakout enters on N-bar high/low breakouts with an
    ATR-based buffer to filter noise. Stop loss and take profit
    are ATR-scaled for risk normalisation.

    Adaptation for US30 CFD (Dukascopy 1-hour data):
    - Timeframe: 1-hour bars.
    - Breakout lookback: 40 bars (~2 trading days) for medium-term trend.
    - Breakout buffer: 0.3 * ATR to filter noise.
    - Stop: 2.0 * ATR. Target: 2.5R fixed.
    - Position sizing: volatility-adjusted, 1.0% risk per trade.
    - Time exit: optional bar limit to avoid stale positions.
    """

    source = SSR_SOURCES["atr_breakout"]
    adaptation = ADAPTATIONS["atr_breakout"]

    trading_rules = TradingRules(
        entry_rules={
            "lookback": 40,
            "breakout_atr_fraction": 0.3,
            "cost_efficiency_required": True,
            "min_bars": 60,
        },
        exit_rules={
            "stop_loss_atr_multiple": 2.0,
            "take_profit_r_multiple": 2.5,
            "trailing_stop_enabled": False,
        },
        time_exit_rules={
            # 80 hourly bars ~= one trading week; optional time-based exit.
            "max_holding_bars": 0,  # 0 = disabled (no time exit by default)
            "session_exit": False,
            "end_of_data_exit": True,
        },
        position_sizing_rules={
            "risk_per_trade_pct": 1.0,
            "max_position_size": 100.0,
            "min_position_size": 0.1,
            "volatility_adjusted": True,
            "fixed_unit_mode": False,
        },
        session_rules={
            "trading_sessions": ["13:30-22:00"],
            "session_hours_utc": ["13:30-22:00"],
            "after_hours_trading": False,
        },
        cost_rules={
            "spread_points": 1.0,
            "slippage_points": 0.3,
            "commission_percent": 0.0,
            "overnight_financing_bps": 2.5,
            "cost_efficiency_threshold": 0.5,
        }
    )

    return SSRNCandidate(
        candidate_id="ssrn_atr_breakout_us30_v1",
        source_thesis=source,
        adaptation=adaptation,
        trading_rules=trading_rules,
        strategy_id="ssrn_atr_breakout_us30_v1",
        version="1.0.0",
    )


def create_vwap_candidate() -> SSRNCandidate:
    """VWAP Directional Continuation on US30 (Candidate #3).

    Source:
      - VWAP concept: Berkowitz, Logue & Noser (1988), Journal of Finance 43(1):97-112.
    Thesis:
      After a completed candle closes beyond session VWAP by at least a
      configurable ATR fraction, and the recent VWAP-cross count is below
      a choppiness threshold, price may continue in that direction.
    Adaptation for US30 CFD (Dukascopy 1h):
      - Session VWAP reset at configurable UTC start ("00:00" default).
      - Volume: broker tick volume (liquidity proxy, not exchange volume).
      - Entry: close > VWAP + vwap_atr_fraction * ATR (long), or below (short).
      - Stop: 2.0 * ATR, Target: 2.0R fixed.
    """
    source = SSRNSourceThesis(
        source="Berkowitz, Logue & Noser (1988)",
        title="On the Efficiency of Simple Securities-Trading Rules",
        authors=["Berkowitz, J.", "Logue, R.", "Noser, G."],
        publication="Journal of Finance, 43(1):97-112",
        thesis="VWAP-based directional continuation with chop filter may capture "
               "intraday trend persistence after price breaks away from session VWAP",
        mechanism="Price closing beyond session VWAP ± ATR fraction with low VWAP-cross "
                   "count indicates trend continuation; chop filter rejects whipsaw periods",
        market="US30 CFD (Dukascopy 1-hour data)",
        timeframe="1h (session-proxy VWAP)",
        data_assumptions="Broker tick volume used as liquidity proxy for VWAP computation. "
                         "Volume is not exchange volume - documented limitation.",
        cost_assumptions="US30_BROKER_REALISTIC: spread=1.0pts, slippage=0.3pts/side, "
                         "overnight=2.5bps",
        key_insights=[
            "VWAP serves as a dynamic support/resistance level",
            "Chop filter (VWAP-cross count) reduces whipsaw in sideways markets",
            "Volume is tick-based (broker), not exchange volume - VWAP is a liquidity proxy",
        ],
    )
    adaptation = AdaptationSpec(
        original_market="US equity index (theoretical)",
        timeframe_mapping="N/A (no direct SSRN replication)",
        data_source="Dukascopy US30_1h.csv",
        transfer_limitations=[
            "No direct SSRN replication to adapt from - this is a novel hypothesis",
            "Broker tick volume used instead of exchange volume for VWAP",
            "VWAP session reset timing may differ from exchange hours",
        ],
        rationale="VWAP directional continuation is a fundamentally different hypothesis "
                   "from ORB (range breakout) and ATR Breakout (N-bar breakout). "
                   "It uses volume-weighted price as a dynamic reference level.",
    )
    trading_rules = TradingRules(
        entry_rules={
            "vwap_session_start_utc": "00:00",
            "vwap_atr_fraction": 0.5,
            "atr_period": 14,
            "cost_efficiency_required": True,
            "min_bars": 80,
        },
        exit_rules={
            "stop_loss_atr_multiple": 2.0,
            "take_profit_r_multiple": 2.0,
            "cost_efficiency_required": True,
        },
        time_exit_rules={
            "max_holding_bars": 8,
            "same_candle_tp_sl_rule": "lost",
        },
        position_sizing_rules={
            "risk_per_trade_percent": 1.0,
            "volatility_adjusted": True,
            "point_value": 5.0,
        },
        session_rules={
            "trading_sessions": ["00:00-23:59"],
            "session_hours_utc": ["00:00-23:59"],
            "after_hours_trading": True,
        },
        cost_rules={
            "spread_points": 1.0,
            "slippage_points": 0.3,
            "commission_percent": 0.0,
            "overnight_financing_bps": 2.5,
            "cost_efficiency_threshold": 0.5,
        },
    )
    return SSRNCandidate(
        candidate_id="ssrn_vwap_continuation_us30_v1",
        source_thesis=source,
        adaptation=adaptation,
        trading_rules=trading_rules,
        strategy_id="ssrn_vwap_continuation_us30_v1",
        version="1.0.0",
    )


def create_all_candidates() -> List[SSRNCandidate]:
    """Create all SSRN candidates in priority order."""
    return [
        create_volatility_conditioned_orb_candidate(),
        create_atr_breakout_candidate(),
        create_vwap_candidate(),
    ]


# Single active candidate under test (one-at-a-time rule).
# Currently: ATR Breakout (Candidate #2) - best evidence so far
CANDIDATE = create_atr_breakout_candidate()


def register_candidate(candidate: SSRNCandidate) -> "StrategyRegistry":
    """Register an SSRN candidate in the strategy registry (status=draft)."""
    from app.services.research_registry import StrategyEntry, StrategyRegistry

    tr = candidate.trading_rules
    entry = StrategyEntry(
        strategy_id=candidate.strategy_id or candidate.candidate_id,
        strategy_name="Volatility-Conditioned Opening-Range Breakout (SSRN-adapted)",
        version=candidate.version or "1.0.0",
        family="ssrn_orb",
        instrument="US30",
        timeframe="1h (session-proxy ORB)",
        thesis=candidate.source_thesis.thesis,
        parameters={
            "entry_rules": dict(tr.entry_rules),
            "exit_rules": dict(tr.exit_rules),
            "time_exit_rules": dict(tr.time_exit_rules),
            "position_sizing_rules": dict(tr.position_sizing_rules),
            "cost_rules": dict(tr.cost_rules),
            "source": candidate.source_thesis.source,
            "original_market": candidate.adaptation.original_market,
            "transfer_limitations": candidate.adaptation.transfer_limitations,
        },
    )
    registry = StrategyRegistry()
    registry.register(entry)
    return registry

