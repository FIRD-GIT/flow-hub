"""Chronological, in-memory, no-look-ahead SMC simulation."""
import math
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional, Tuple

import numpy as np
import pandas as pd
from zoneinfo import ZoneInfo

from app.models.instrument_profile import InstrumentProfile
from app.services import smc_analysis

DISCLAIMER = ("Historical simulation only. It uses simplified assumptions and is not "
              "investment advice, a profitability claim, or evidence of future performance.")
WARMUP_CANDLES = 25


@dataclass
class BacktestConfig:
    symbols: List[str]
    timeframe: str = "15m"
    lookback_days: int = 30
    initial_capital: float = 10000.0
    risk_per_trade_percent: float = 0.5
    max_total_risk_percent: float = 2.0
    signal_expiry_hours: int = 24
    signal_cooldown_minutes: int = 15
    fee_percent_per_side: float = 0.10
    slippage_percent_per_side: float = 0.05
    require_liquidity_sweep: bool = False
    # --- Execution-assumption flags (Stage 1: explicit, configurable) --------
    # allow_same_candle_entry_exit: when False (default) a position may only
    #   exit on a candle STRICTLY AFTER its entry candle; the same-candle
    #   entry+exit resolution is skipped and the position stays open for later
    #   candles. True restores resolving TP/SL on the entry candle itself
    #   (the historical engine behaviour).
    allow_same_candle_entry_exit: bool = False
    # same_candle_tp_sl_rule: how to score a candle where BOTH take-profit and
    #   stop-loss are touched (intrabar order is unknowable from OHLC):
    #   "lost"    - conservative default, assume the stop was hit first;
    #   "won"     - optimistic sensitivity variant, assume the target first;
    #   "partial" - currently falls back to "lost" (TODO: half-fill model).
    same_candle_tp_sl_rule: Literal["lost", "won", "partial"] = "lost"
    # slippage_model: fill-cost model used by _slip(). Only "fixed_bps"
    #   (slippage_percent_per_side applied adversely per side) is implemented;
    #   run_backtest() refuses anything else instead of silently changing cost
    #   assumptions between compared runs.
    slippage_model: Literal["fixed_bps", "volatility_scaled"] = "fixed_bps"
    # close_positions_at_end: when True (default, conservative) any position
    # still open after the last available bar is force-closed on that bar at
    # its close price, with the normal adverse slippage and exit fee, and is
    # recorded with outcome/exit_reason "end_of_data". False preserves the
    # historical behaviour in which such positions silently disappeared from
    # the ledger (no row, no realised P&L, no equity effect).
    close_positions_at_end: bool = True
    # --- Stage 2: session filtering controls --------------------------------
    # session_filter: when True, only accept candidate signals whose candle
    #   timestamp falls within a configured session window for the symbol.
    #   When False (default), backward compatible with prior behaviour.
    session_filter: bool = False
    # session_timezone: timezone for interpreting session windows; defaults to UTC
    session_timezone: str = "UTC"
    # --- Strategy selection --------------------------------------------------
    # strategy: which signal family to run. "smc" = Bot 1 (structure/liquidity),
    #   "trend_breakout" = Bot 2 (Donchian breakout + ATR stops).
    strategy: Literal["smc", "trend_breakout", "htf_trend", "orb",
                       "vol_momentum", "mr_regime"] = "smc"
    # --- Bot 2: trend-breakout parameters ------------------------------------
    bot2_lookback: int = 20
    bot2_atr_period: int = 14
    bot2_r_multiple: float = 3.0
    bot2_atr_stop_mult: float = 2.0
    bot2_use_session: bool = True
    # --- Session windows (runtime, injected for Bot 2) -----------------------
    session_windows: Optional[List[Tuple[int, ...]]] = None
    # --- Regime tagging / gating ---------------------------------------------
    regime_tag: bool = True
    regime_gate: bool = False
    regime_vol_lookback: int = 40
    regime_vol_percentile: float = 80.0
    regime_chop_threshold: float = 0.6
    # --- Strategy family: shared parameters ----------------------------------
    atr_period: int = 14
    atr_stop_mult: float = 2.0
    r_multiple: float = 3.0
    # --- HTF trend -----------------------------------------------------------
    htf_ema_period: int = 50
    pullback_ema_period: int = 20
    pullback_buffer: float = 0.002
    # --- ORB -----------------------------------------------------------------
    orb_minutes: int = 60
    orb_session_start_utc: str = "14:30"
    # --- Vol momentum --------------------------------------------------------
    mom_period: int = 10
    vol_lookback: int = 100
    vol_pct_low: float = 20.0
    vol_pct_high: float = 80.0
    # --- Mean reversion with regime protection -------------------------------
    rsi_period: int = 14
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0
    chop_lookback: int = 50
    chop_threshold: float = 0.25
    mr_target_mult: float = 1.5


def _ts(value: Any) -> datetime:
    value = value.to_pydatetime() if hasattr(value, "to_pydatetime") else value
    if getattr(value, "tzinfo", None):
        value = value.astimezone().replace(tzinfo=None)
    return value


def _frame(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    result.columns = [str(c).lower().replace(" ", "_") for c in result.columns]
    missing = {"open", "high", "low", "close"} - set(result.columns)
    if missing:
        raise ValueError(f"market data missing columns: {', '.join(sorted(missing))}")
    if not isinstance(result.index, pd.DatetimeIndex):
        if "time" not in result.columns:
            raise ValueError("market data must have a DatetimeIndex")
        result["time"] = pd.to_datetime(result["time"], utc=True)
        result = result.set_index("time")
    result.index = pd.to_datetime(result.index, utc=True).tz_localize(None)
    # Coerce numeric OHLCV columns to float (Kraken returns strings).
    for col in ("open", "high", "low", "close", "vwap", "volume"):
        if col in result.columns:
            result[col] = pd.to_numeric(result[col], errors="coerce")
    # Drop rows where any OHLC is NaN after coercion.
    result = result.dropna(subset=["open", "high", "low", "close"])
    return result.sort_index()[~result.index.duplicated(keep="last")]


def _slip(price: float, direction: str, percent: float, entry: bool) -> float:
    """Apply the 'fixed_bps' slippage model: percent per side, always adverse
    to the position (worse entry, worse exit) for long and short alike."""
    rate = percent / 100
    if direction == "long":
        return price * (1 + rate if entry else 1 - rate)
    return price * (1 - rate if entry else 1 + rate)


# --- Stage 2: per-instrument cost resolution and session filtering ----------

def _resolve_symbol_costs(config: BacktestConfig, symbol: str,
                          profiles: Optional[Dict[str, InstrumentProfile]]) -> Tuple[float, float, float, float, Optional[List[Tuple[int, ...]]]]:
    """Resolve effective costs and session windows for a symbol.

    Returns: (fee_percent_per_side, slippage_percent_per_side,
              risk_percent_per_trade, max_concurrent_risk_percent,
              session_windows_or_None)

    Session windows are (start_minute, end_minute, timezone_name) tuples so
    that candidates can be converted from naive UTC into the window's own
    timezone (e.g. US30's 09:30-16:00 America/New_York session).
    """
    if profiles and symbol.upper() in profiles:
        profile = profiles[symbol.upper()]
        windows = None
        if config.session_filter:
            windows = []
            for w in profile.session_windows:
                start_min = w.start // 100 * 60 + w.start % 100 if isinstance(w.start, int) else w.start
                end_min = w.end // 100 * 60 + w.end % 100 if isinstance(w.end, int) else w.end
                # Convert from HHMM to minutes
                if isinstance(start_min, str):
                    start_min = int(start_min.split(":")[0]) * 60 + int(start_min.split(":")[1])
                if isinstance(end_min, str):
                    end_min = int(end_min.split(":")[0]) * 60 + int(end_min.split(":")[1])
                # Keep the window's timezone so candidates can be converted
                # from naive UTC to the window's local time (DST-aware).
                windows.append((start_min, end_min, getattr(w, "timezone", "UTC") or "UTC"))
        return (
            profile.fee_percent_per_side,
            profile.slippage_percent_per_side,
            profile.risk_percent_per_trade,
            profile.max_concurrent_open_risk_percent,
            windows,
        )
    return (
        config.fee_percent_per_side,
        config.slippage_percent_per_side,
        config.risk_per_trade_percent,
        config.max_total_risk_percent,
        None,
    )


def _is_session_allowed(timestamp: datetime, windows: Optional[List[Tuple[int, ...]]]) -> bool:
    """Check if a timestamp (naive UTC) falls within any allowed session window.

    windows: list of (start_minute_of_day, end_minute_of_day) tuples, or
    (start, end, timezone_name) tuples. Plain minute tuples are interpreted as
    UTC; tuples carrying a timezone name convert the naive-UTC timestamp into
    that timezone first (DST-aware via zoneinfo).
    If windows is None or empty, all times are allowed (backward compat).
    """
    if not windows:
        return True
    for window in windows:
        start_min, end_min = window[0], window[1]
        if len(window) >= 3 and window[2] and str(window[2]) != "UTC":
            try:
                local = timestamp.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(str(window[2])))
            except Exception:
                local = timestamp
            minute_of_day = local.hour * 60 + local.minute
        else:
            minute_of_day = timestamp.hour * 60 + timestamp.minute
        if start_min < end_min:
            if start_min <= minute_of_day < end_min:
                return True
        else:  # overnight window (e.g., 22:00-06:00)
            if minute_of_day >= start_min or minute_of_day < end_min:
                return True
    return False


def _compute_regime(history: pd.DataFrame, config: BacktestConfig) -> Dict[str, Any]:
    """Compute regime tags from past data only (no look-ahead).

    Returns a dict with:
      - vol_percentile: realised-vol percentile (0-100) over the lookback window.
      - trend_proxy: +1 strong uptrend .. -1 strong downtrend, near 0 = chop/range.
      - is_high_vol: vol_percentile >= config.regime_vol_percentile.
      - is_chop: abs(trend_proxy) < config.regime_chop_threshold.
    All inputs are completed bars through the evaluation timestamp.
    """
    lb = max(config.regime_vol_lookback, 20)
    if history is None or len(history) < lb:
        return {"vol_percentile": None, "trend_proxy": None,
                "is_high_vol": False, "is_chop": False}
    recent = history.iloc[-lb:]
    closes = recent["close"].values
    # Realised volatility: std of log returns, annualised-ish scale not needed
    # for percentile ranking; we rank within the same window.
    log_ret = np.diff(np.log(closes + 1e-12))
    if len(log_ret) < 5:
        return {"vol_percentile": None, "trend_proxy": None,
                "is_high_vol": False, "is_chop": False}
    current_vol = float(np.std(log_ret[-10:])) if len(log_ret) >= 10 else float(np.std(log_ret))
    # Percentile of current vol vs the rolling vol distribution in the window.
    rolling_vols = []
    for start in range(0, len(log_ret) - 9, 5):
        rolling_vols.append(float(np.std(log_ret[start:start + 10])))
    if not rolling_vols:
        vol_pct = 50.0
    else:
        vol_pct = sum(1 for v in rolling_vols if v <= current_vol) / len(rolling_vols) * 100.0
    # Trend proxy: normalised slope of a linear fit to closes over the window.
    n = len(closes)
    xs = np.arange(n)
    x_mean, y_mean = xs.mean(), closes.mean()
    denom = float(np.sum((xs - x_mean) ** 2))
    slope = float(np.sum((xs - x_mean) * (closes - y_mean)) / denom) if denom > 0 else 0.0
    # Normalise slope by mean price so it's dimensionless, then squash to [-1, 1].
    norm_slope = slope / (abs(y_mean) + 1e-12) * n
    trend_proxy = float(max(-1.0, min(1.0, norm_slope * 5.0)))
    return {
        "vol_percentile": round(vol_pct, 2),
        "trend_proxy": round(trend_proxy, 4),
        "is_high_vol": vol_pct >= config.regime_vol_percentile,
        "is_chop": abs(trend_proxy) < config.regime_chop_threshold,
    }


def _end_of_data_close(position: Dict[str, Any], candle_at: datetime, candle: Any,
                       config: BacktestConfig) -> Dict[str, Any]:
    """Force-close a still-open position on the final available bar at its
    close price, using the normal adverse slippage and exit fee (Stage 4.0).
    Outcome and exit_reason are both "end_of_data"; the close can be a profit
    or a loss - only the fill/cost assumptions are conservative."""
    direction = position["signal"]["signal_type"]
    close = float(candle["close"])
    # Use per-symbol costs from the position if available, falling back to config defaults.
    fee_pct = position.get("fee_percent_per_side", config.fee_percent_per_side)
    slip_pct = position.get("slippage_percent_per_side", config.slippage_percent_per_side)
    filled_exit = _slip(close, direction, slip_pct, False)
    quantity, filled_entry = position["quantity"], position["filled_entry"]
    entry_notional, exit_notional = abs(filled_entry * quantity), abs(filled_exit * quantity)
    entry_fee = entry_notional * fee_pct / 100
    exit_fee = exit_notional * fee_pct / 100
    gross = (filled_exit - filled_entry) * quantity * (1 if direction == "long" else -1)
    return {"outcome": "end_of_data", "exit_reason": "end_of_data",
            "intended_exit": close, "filled_exit": filled_exit, "exit_timestamp": candle_at,
            "entry_notional": entry_notional, "exit_notional": exit_notional,
            "entry_fee": entry_fee, "exit_fee": exit_fee,
            "total_fee": entry_fee + exit_fee, "fees_usd": entry_fee + exit_fee,
            "gross_pnl_usd": gross, "net_pnl_usd": gross - entry_fee - exit_fee,
            "slippage_usd": (abs(position["signal"]["entry"] - filled_entry) * quantity
                             + abs(close - filled_exit) * quantity),
            "ambiguous_candle": False}


def _blank(signal: Dict[str, Any], outcome: str = "not_triggered") -> Dict[str, Any]:
    return {"symbol": signal["symbol"], "direction": signal["signal_type"], "signal_timestamp": signal["timestamp"],
            "intended_entry": float(signal["entry"]), "filled_entry": None, "entry_timestamp": None,
            "intended_exit": None, "filled_exit": None, "exit_timestamp": None,
            "stop_loss": float(signal["stop_loss"]), "take_profit": float(signal["take_profit"]),
            "quantity": 0.0, "entry_notional": 0.0, "exit_notional": 0.0,
            "entry_fee": 0.0, "exit_fee": 0.0, "total_fee": 0.0, "fees_usd": 0.0,
            "gross_pnl_usd": 0.0, "net_pnl_usd": 0.0, "slippage_usd": 0.0,
            "outcome": outcome, "exit_reason": None, "ambiguous_candle": False, "rationale": signal.get("smc_reasons", []),
            # Regime tags (None when regime_tag is disabled).
            "regime_vol_percentile": signal.get("regime_vol_percentile"),
            "regime_trend_proxy": signal.get("regime_trend_proxy"),
            "regime_is_high_vol": signal.get("regime_is_high_vol"),
            "regime_is_chop": signal.get("regime_is_chop")}


def _candidate(symbol: str, history: pd.DataFrame, timestamp: datetime, config: Optional[BacktestConfig] = None) -> Optional[Dict[str, Any]]:
    """Build one candidate from information available through timestamp only.

    Dispatches to the configured strategy ("smc" = Bot 1, "trend_breakout" =
    Bot 2, plus "htf_trend", "orb", "vol_momentum", "mr_regime").
    """
    strategy = getattr(config, "strategy", "smc") if config else "smc"
    signal = None
    if strategy == "trend_breakout":
        from app.services import bot2_trend_breakout
        signal = bot2_trend_breakout.generate_signal(symbol, history, timestamp, config)
    elif strategy == "htf_trend":
        from app.services.strategy_families import generate_htf_trend_signal
        signal = generate_htf_trend_signal(symbol, history, timestamp, config)
    elif strategy == "orb":
        from app.services.strategy_families import generate_orb_signal
        signal = generate_orb_signal(symbol, history, timestamp, config)
    elif strategy == "vol_momentum":
        from app.services.strategy_families import generate_vol_momentum_signal
        signal = generate_vol_momentum_signal(symbol, history, timestamp, config)
    elif strategy == "mr_regime":
        from app.services.strategy_families import generate_mr_regime_signal
        signal = generate_mr_regime_signal(symbol, history, timestamp, config)
    else:
        structure = smc_analysis.analyze_structure(history)
        liquidity = smc_analysis.analyze_liquidity(history)
        bias = smc_analysis.compute_bias(structure, liquidity)
        signal = smc_analysis.build_signal(
            symbol, history, structure, liquidity, bias,
            float(history["close"].iloc[-1]), require_liquidity_sweep=False,
        )
        if signal:
            signal["sweep_qualified"] = bool(liquidity.get("recent_sweep", False))
            if liquidity.get("last_candle_bullish_sweep"):
                signal["sweep_side"] = "bullish"
            elif liquidity.get("last_candle_bearish_sweep"):
                signal["sweep_side"] = "bearish"
            else:
                signal["sweep_side"] = None
    if signal:
        signal["timestamp"] = timestamp
        if config and getattr(config, "regime_tag", False):
            regime = _compute_regime(history, config)
            signal["regime_vol_percentile"] = regime.get("vol_percentile")
            signal["regime_trend_proxy"] = regime.get("trend_proxy")
            signal["regime_is_high_vol"] = regime.get("is_high_vol")
            signal["regime_is_chop"] = regime.get("is_chop")
    return signal


def _resolve(position: Dict[str, Any], candle_at: datetime, candle: Any, config: BacktestConfig,
             fee_pct: Optional[float] = None, slip_pct: Optional[float] = None) -> Optional[Dict[str, Any]]:
    signal, direction = position["signal"], position["signal"]["signal_type"]
    high, low = float(candle["high"]), float(candle["low"])
    target, stop = float(signal["take_profit"]), float(signal["stop_loss"])
    target_hit = high >= target if direction == "long" else low <= target
    stop_hit = low <= stop if direction == "long" else high >= stop
    if not target_hit and not stop_hit:
        return None
    ambiguous = target_hit and stop_hit
    if ambiguous:
        # Intrabar order is unknowable from OHLC data; same_candle_tp_sl_rule
        # selects the assumption. "partial" currently falls back to "lost";
        # TODO: implement a half-fill model (half at target, half at stop) and
        # a dedicated outcome once the report schema can carry it.
        if config.same_candle_tp_sl_rule == "won":
            intended_exit, outcome, exit_reason = target, "won", "tp"
        else:  # "lost" (conservative default) and "partial" (see TODO above)
            intended_exit, outcome, exit_reason = stop, "lost", "sl"
    else:
        intended_exit = stop if stop_hit else target
        outcome = "lost" if stop_hit else "won"
        exit_reason = "sl" if stop_hit else "tp"
    # Use per-symbol costs if provided, otherwise fall back to config
    fee_pct = fee_pct if fee_pct is not None else config.fee_percent_per_side
    slip_pct = slip_pct if slip_pct is not None else config.slippage_percent_per_side
    filled_exit = _slip(intended_exit, direction, slip_pct, False)
    quantity, filled_entry = position["quantity"], position["filled_entry"]
    entry_notional, exit_notional = abs(filled_entry * quantity), abs(filled_exit * quantity)
    entry_fee = entry_notional * fee_pct / 100
    exit_fee = exit_notional * fee_pct / 100
    gross = (filled_exit - filled_entry) * quantity * (1 if direction == "long" else -1)
    return {"outcome": outcome, "exit_reason": exit_reason, "direction": direction, "intended_exit": intended_exit, "filled_exit": filled_exit, "exit_timestamp": candle_at,
            "entry_notional": entry_notional, "exit_notional": exit_notional, "entry_fee": entry_fee,
            "exit_fee": exit_fee, "total_fee": entry_fee + exit_fee, "fees_usd": entry_fee + exit_fee,
            "gross_pnl_usd": gross, "net_pnl_usd": gross - entry_fee - exit_fee,
            "slippage_usd": abs(signal["entry"] - filled_entry) * quantity + abs(intended_exit - filled_exit) * quantity,
            "ambiguous_candle": ambiguous}


def _blank(signal: Dict[str, Any], outcome: str) -> Dict[str, Any]:
    """Create a base trade dict with signal metadata and outcome."""
    return {"symbol": signal["symbol"], "signal_type": signal["signal_type"], "direction": signal["signal_type"],
            "signal_timestamp": signal["timestamp"], "intended_entry": float(signal["entry"]),
            "entry": signal["entry"], "stop_loss": signal["stop_loss"], "take_profit": signal["take_profit"],
            "smc_reasons": signal.get("smc_reasons", []), "outcome": outcome,
            "entry_notional": 0.0, "exit_notional": 0.0, "entry_fee": 0.0, "exit_fee": 0.0,
            "total_fee": 0.0, "fees_usd": 0.0, "gross_pnl_usd": 0.0, "net_pnl_usd": 0.0,
            "slippage_usd": 0.0}


def run_backtest(data: Dict[str, pd.DataFrame], config: BacktestConfig,
                 instrument_profiles: Optional[Dict[str, InstrumentProfile]] = None) -> Dict[str, Any]:
    if config.slippage_model != "fixed_bps":
        # Fail fast: silently falling back to fixed_bps would make cost
        # assumptions inconsistent between runs being compared.
        raise NotImplementedError(
            f"slippage_model={config.slippage_model!r} is not implemented; "
            "only 'fixed_bps' is supported."
        )
    frames = {symbol: _frame(data[symbol]) for symbol in config.symbols}
    warnings, ranges = [], {}
    
    # --- Stage 2: Resolve per-symbol costs and session windows ---
    symbol_costs: Dict[str, Dict[str, Any]] = {}
    session_filter_active = config.session_filter and instrument_profiles is not None
    for symbol in config.symbols:
        fee_pct, slip_pct, risk_pct, max_risk_pct, windows = _resolve_symbol_costs(
            config, symbol, instrument_profiles
        )
        symbol_costs[symbol] = {
            "fee_percent_per_side": fee_pct,
            "slippage_percent_per_side": slip_pct,
            "risk_percent_per_trade": risk_pct,
            "max_concurrent_open_risk_percent": max_risk_pct,
            "session_windows": windows,
        }

    # Inject merged session windows into config so Bot 2 can respect them.
    if getattr(config, "strategy", "smc") == "trend_breakout" and config.session_filter:
        all_windows = []
        for sc in symbol_costs.values():
            if sc.get("session_windows"):
                all_windows.extend(sc["session_windows"])
        if all_windows:
            config = replace(config, session_windows=all_windows)

    for symbol, frame in frames.items():
        if frame.empty:
            warnings.append(f"No data returned for {symbol}.")
            continue
        start = frame.index[-1] - timedelta(days=config.lookback_days)
        frames[symbol] = frame[frame.index >= start]
        frame = frames[symbol]
        # Attach pre-computed indicator columns for strategy families.
        from app.services.strategy_data import prepare_data
        frame = prepare_data(frame, config.strategy, config)
        frames[symbol] = frame
        ranges[symbol] = {"start": frame.index[0], "end": frame.index[-1], "candles": len(frame)}
        if (frame.index[-1] - frame.index[0]).total_seconds() < config.lookback_days * 86400 * 0.9:
            warnings.append(f"{symbol}: available data is shorter than requested {config.lookback_days} days.")

    pending, open_positions, last_signal_at = {}, {}, {}
    trades, equity_curve = [], []
    flow = {"raw_candidate_signals": 0, "accepted_setups": 0, "skipped_pending_setup": 0, "skipped_open_position": 0,
            "skipped_cooldown": 0, "skipped_risk_limit": 0, "triggered_trades": 0, "not_triggered_setups": 0,
            "expired_trades": 0, "won_trades": 0, "lost_trades": 0, "ambiguous_candle_losses": 0,
            "end_of_data_closes": 0,
            "sweep_qualified_signals": 0, "signals_rejected_by_sweep": 0,
            "bullish_sweeps": 0, "bearish_sweeps": 0,
            "signals_rejected_by_regime": 0}
    equity, peak, max_dd, max_risk = config.initial_capital, config.initial_capital, 0.0, 0.0
    events = sorted({timestamp for frame in frames.values() for timestamp in frame.index})

    for timestamp in events:
        for symbol, state in list(pending.items()):
            candle_df = frames[symbol][frames[symbol].index == timestamp]
            if candle_df.empty or timestamp <= state["signal"]["timestamp"]:
                continue
            candle = candle_df.iloc[0]
            if timestamp > state["expiry"]:
                trades.append(_blank(state["signal"], "not_triggered")); del pending[symbol]; flow["not_triggered_setups"] += 1; continue
            intended, direction = float(state["signal"]["entry"]), state["signal"]["signal_type"]
            if not float(candle["low"]) <= intended <= float(candle["high"]):
                continue
            sc = symbol_costs[symbol]
            current_risk = sum(position["risk_percent"] for position in open_positions.values())
            if current_risk + sc["risk_percent_per_trade"] > sc["max_concurrent_open_risk_percent"]:
                flow["skipped_risk_limit"] += 1
                continue
            filled = _slip(intended, direction, sc["slippage_percent_per_side"], True)
            stop = float(state["signal"]["stop_loss"])
            quantity = equity * sc["risk_percent_per_trade"] / 100 / abs(filled - stop)
            position = {"signal": state["signal"], "filled_entry": filled, "entry_timestamp": timestamp, "quantity": quantity, "risk_percent": sc["risk_percent_per_trade"],
                        "fee_percent_per_side": sc["fee_percent_per_side"], "slippage_percent_per_side": sc["slippage_percent_per_side"]}
            del pending[symbol]; open_positions[symbol] = position; flow["triggered_trades"] += 1
            # Same-candle entry+exit is opt-in: when disabled (default), skip
            # the entry-candle resolution entirely so the exit can only happen
            # on a later candle (the open-positions loop below already skips
            # candles at/before the entry timestamp).
            # Resolve with per-symbol costs for entry
            resolved = _resolve(position, timestamp, candle, config, sc["fee_percent_per_side"], sc["slippage_percent_per_side"]) if config.allow_same_candle_entry_exit else None
            if resolved:
                trade = _blank(state["signal"], resolved["outcome"]); trade.update({**position, **resolved}); trades.append(trade); equity += resolved["net_pnl_usd"]; open_positions.pop(symbol, None); flow["ambiguous_candle_losses"] += int(resolved["ambiguous_candle"])

        for symbol, position in list(open_positions.items()):
            candle_df = frames[symbol][frames[symbol].index == timestamp]
            if candle_df.empty or timestamp <= position["entry_timestamp"]:
                continue
            # Resolve with per-symbol costs for exit
            sc = symbol_costs[symbol]
            resolved = _resolve(position, timestamp, candle_df.iloc[0], config, sc["fee_percent_per_side"], sc["slippage_percent_per_side"])
            if resolved:
                trade = _blank(position["signal"], resolved["outcome"]); trade.update({**position, **resolved}); trades.append(trade); equity += resolved["net_pnl_usd"]; open_positions.pop(symbol, None); flow["ambiguous_candle_losses"] += int(resolved["ambiguous_candle"])

        open_risk = sum(position["risk_percent"] for position in open_positions.values()); max_risk = max(max_risk, open_risk); peak = max(peak, equity); max_dd = max(max_dd, (peak - equity) / peak * 100); equity_curve.append({"timestamp": timestamp, "equity": equity, "drawdown_percent": (peak - equity) / peak * 100})

        for symbol, frame in frames.items():
            if timestamp not in frame.index or len(frame.loc[:timestamp]) < WARMUP_CANDLES:
                continue
            # --- Stage 2: Session filter ---
            if session_filter_active:
                windows = symbol_costs[symbol]["session_windows"]
                if not _is_session_allowed(timestamp, windows):
                    continue
            flow["raw_candidate_signals"] += 1
            if symbol in pending: flow["skipped_pending_setup"] += 1; continue
            if symbol in open_positions: flow["skipped_open_position"] += 1; continue
            if symbol in last_signal_at and timestamp < last_signal_at[symbol] + timedelta(minutes=config.signal_cooldown_minutes):
                flow["skipped_cooldown"] += 1; continue
            # Use per-symbol risk limit
            sc = symbol_costs[symbol]
            current_risk = sum(position["risk_percent"] for position in open_positions.values())
            if current_risk + sc["risk_percent_per_trade"] > sc["max_concurrent_open_risk_percent"]:
                flow["skipped_risk_limit"] += 1
                continue
            history = frame.loc[:timestamp]
            signal = _candidate(symbol, history, timestamp, config)
            if signal:
                flow["sweep_qualified_signals"] += int(signal.get("sweep_qualified", False))
                if signal.get("sweep_side") == "bullish":
                    flow["bullish_sweeps"] += 1
                elif signal.get("sweep_side") == "bearish":
                    flow["bearish_sweeps"] += 1
                if config.require_liquidity_sweep and not signal.get("sweep_qualified", False):
                    flow["signals_rejected_by_sweep"] += 1
                    signal = None  # R1 gate: only sweep-qualified setups proceed
            # --- Regime gate: skip worst volatility/trend regimes ------------
            if signal and config.regime_gate:
                is_high_vol = bool(signal.get("regime_is_high_vol", False))
                is_chop = bool(signal.get("regime_is_chop", False))
                if is_high_vol and is_chop:
                    flow["signals_rejected_by_regime"] += 1
                    signal = None
            if signal:
                signal["timestamp"] = timestamp; pending[symbol] = {"signal": signal, "expiry": timestamp + timedelta(hours=config.signal_expiry_hours)}; last_signal_at[symbol] = timestamp; flow["accepted_setups"] += 1

    # Stage 4.0: force-close positions still open after the final bar so the
    # ledger, realised P&L, equity curve and drawdown account for every fill.
    if config.close_positions_at_end:
        for symbol, position in list(open_positions.items()):
            frame = frames[symbol]
            if frame.empty:
                continue  # no bar exists to close on; cannot happen for filled positions
            resolved = _end_of_data_close(position, frame.index[-1], frame.iloc[-1], config)
            trade = _blank(position["signal"], "end_of_data")
            trade.update({**position, **resolved})
            trades.append(trade)
            equity += resolved["net_pnl_usd"]
            peak = max(peak, equity)
            flow["end_of_data_closes"] += 1
            final_point = {"timestamp": frame.index[-1], "equity": equity,
                           "drawdown_percent": (peak - equity) / peak * 100}
            if equity_curve and equity_curve[-1]["timestamp"] == frame.index[-1]:
                equity_curve[-1] = final_point  # update, don't duplicate the timestamp
            else:
                equity_curve.append(final_point)
        open_positions.clear()

    for state in pending.values():
        trades.append(_blank(state["signal"], "not_triggered")); flow["not_triggered_setups"] += 1
    for trade in trades:
        flow["won_trades"] += trade["outcome"] == "won"; flow["lost_trades"] += trade["outcome"] == "lost"; flow["expired_trades"] += trade["outcome"] == "expired"
    resolved = [t for t in trades if t["outcome"] in {"won", "lost"}]; wins = [t for t in resolved if t["outcome"] == "won"]; losses = [t for t in resolved if t["outcome"] == "lost"]
    holding = [(t["exit_timestamp"] - t["entry_timestamp"]).total_seconds() / 60 for t in trades if t.get("exit_timestamp") and t.get("entry_timestamp")]; entry_wait = [(t["entry_timestamp"] - t["signal_timestamp"]).total_seconds() / 60 for t in trades if t.get("entry_timestamp")]
    diagnostics = {**flow, "maximum_concurrent_risk_percent": max_risk, "average_holding_minutes": sum(holding) / len(holding) if holding else 0.0, "average_time_to_entry_minutes": sum(entry_wait) / len(entry_wait) if entry_wait else 0.0, "turnover_notional_usd": sum(t["entry_notional"] + t["exit_notional"] for t in trades)}
    
    # Stage 2: Build assumptions manifest
    assumptions_manifest = {
        "instrument_profiles": {
            symbol: {
                "point_value": profile.point_value,
                "fee_percent_per_side": profile.fee_percent_per_side,
                "slippage_percent_per_side": profile.slippage_percent_per_side,
                "risk_percent_per_trade": profile.risk_percent_per_trade,
                "max_concurrent_open_risk_percent": profile.max_concurrent_open_risk_percent,
                "session_windows": [
                    {"start": w.start, "end": w.end, "timezone": w.timezone}
                    for w in profile.session_windows
                ],
            }
            for symbol, profile in (instrument_profiles or {}).items()
        },
        "global_settings": {
            "strategy": config.strategy,
            "allow_same_candle_entry_exit": config.allow_same_candle_entry_exit,
            "same_candle_tp_sl_rule": config.same_candle_tp_sl_rule,
            "require_liquidity_sweep": config.require_liquidity_sweep,
            "signal_cooldown_minutes": config.signal_cooldown_minutes,
            "signal_expiry_hours": config.signal_expiry_hours,
            "close_positions_at_end": config.close_positions_at_end,
            "initial_capital": config.initial_capital,
            "regime_tag": config.regime_tag,
            "regime_gate": config.regime_gate,
        },
        "data": {
            "timeframe": config.timeframe,
            "lookback_days": config.lookback_days,
            "warmup_candles": WARMUP_CANDLES,
            "actual_data_ranges": ranges,
        },
        "warnings": warnings,
    }
    
    return {"config": config.__dict__, "actual_data_ranges": ranges, "warnings": warnings, "signal_flow": diagnostics, "diagnostics": diagnostics, "summary": {"initial_capital": config.initial_capital, "final_equity": equity, "total_signals": len(trades), "executed_trades": sum(t.get("filled_entry") is not None for t in trades), "won_trades": len(wins), "lost_trades": len(losses), "expired_trades": flow["expired_trades"], "not_triggered_trades": flow["not_triggered_setups"], "ambiguous_candles": flow["ambiguous_candle_losses"], "end_of_data_closes": flow["end_of_data_closes"], "gross_pnl_usd": sum(t["gross_pnl_usd"] for t in trades), "net_pnl_usd": sum(t["net_pnl_usd"] for t in trades), "total_fees_usd": sum(t["total_fee"] for t in trades), "win_rate_percent": len(wins) / len(resolved) * 100 if resolved else 0.0, "maximum_drawdown_percent": max_dd, "maximum_concurrent_risk_percent": max_risk}, "trades": trades[:500], "equity_curve": equity_curve[::max(1, len(equity_curve) // 500)], "assumptions_manifest": assumptions_manifest, "disclaimer": DISCLAIMER}


def run_walk_forward(
    data: Dict[str, pd.DataFrame],
    config: BacktestConfig,
    symbol: str,
    split_ratio: float = 0.7,
    instrument_profiles: Optional[Dict[str, InstrumentProfile]] = None,
) -> Dict[str, Any]:
    """Chronological hold-out split evaluation for a single symbol.

    Splits the symbol's frame into a strictly earlier in-sample segment and a
    strictly later out-of-sample segment, then runs two fully independent
    backtests (fresh engine state per call: no trades, signals, indicators,
    positions or equity carry over) and returns both reports plus the split
    metadata.

    This is a single fixed-ratio chronological hold-out. It is NOT a
    substitute for multi-window walk-forward testing and on its own proves
    nothing about profitability or live-trading readiness.

    Boundary handling: BacktestConfig has no start/end timestamps; the
    evaluation window is controlled by the frame slices passed to
    run_backtest. Each segment receives an independent config copy
    (dataclasses.replace) whose lookback_days is raised to cover the full
    segment span, so run_backtest's internal lookback trim cannot silently
    shrink a segment to its trailing lookback window. The caller's config and
    frames are never mutated; a non-monotonic index is sorted on a defensive
    copy (documented behaviour), leaving the original object untouched.
    """
    if symbol not in data:
        raise ValueError(f"symbol {symbol!r} not found in data keys: {sorted(data)}")
    if not 0.0 < split_ratio < 1.0:
        raise ValueError(f"split_ratio must be strictly between 0 and 1, got {split_ratio!r}")
    raw = data[symbol]
    if not isinstance(raw.index, pd.DatetimeIndex):
        raise ValueError("walk-forward evaluation requires a DatetimeIndex frame")
    # Defensive sort on a copy only when needed; the caller's frame is sacred.
    frame = raw if raw.index.is_monotonic_increasing else raw.sort_index()
    if frame.empty:
        raise ValueError(f"frame for {symbol!r} is empty")

    train_end_idx = int(len(frame) * split_ratio)
    train_frame = frame.iloc[:train_end_idx].copy()
    test_frame = frame.iloc[train_end_idx:].copy()
    if len(train_frame) < WARMUP_CANDLES or len(test_frame) < WARMUP_CANDLES:
        raise ValueError(
            f"not enough rows for a {split_ratio:g} split of {len(frame)} bars: "
            f"train={len(train_frame)}, test={len(test_frame)}; each segment needs "
            f">= {WARMUP_CANDLES} bars (engine warm-up requirement)"
        )
    if test_frame.index[0] <= train_frame.index[-1]:
        raise ValueError(
            "duplicate timestamps straddle the split boundary; the out-of-sample "
            "segment must start strictly after the in-sample segment ends"
        )

    def segment_config(segment: pd.DataFrame) -> BacktestConfig:
        # Independent per-segment config: aligned to the evaluated symbol and
        # covering the whole segment span so run_backtest's lookback trim is a
        # no-op and the slice itself defines the evaluation window.
        span_days = (segment.index[-1] - segment.index[0]).total_seconds() / 86400.0
        return replace(config, symbols=[symbol],
                       lookback_days=max(config.lookback_days, math.ceil(span_days)))

    report_in = run_backtest(data={symbol: train_frame}, config=segment_config(train_frame),
                             instrument_profiles=instrument_profiles)
    report_out = run_backtest(data={symbol: test_frame}, config=segment_config(test_frame),
                              instrument_profiles=instrument_profiles)

    def bounds(segment: pd.DataFrame) -> tuple:
        return _ts(segment.index[0]).isoformat(), _ts(segment.index[-1]).isoformat()

    train_start, train_end = bounds(train_frame)
    test_start, test_end = bounds(test_frame)
    return {
        "symbol": symbol,
        "split_ratio": split_ratio,
        "train_bars": len(train_frame),
        "test_bars": len(test_frame),
        "train_start": train_start,
        "train_end": train_end,
        "test_start": test_start,
        "test_end": test_end,
        "in_sample": report_in,
        "out_of_sample": report_out,
    }


def _window_extras(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Derive per-window diagnostics from the trade ledger. Profit factor is
    NET of fees (gross-profit / |gross-loss|) over CLOSED trades - won, lost
    and end_of_data closes all carry realised P&L. Win-rate pooling elsewhere
    uses only 'won'/'lost' outcomes (end_of_data has no tp/sl verdict)."""
    resolved = [t for t in trades if t.get("outcome") in ("won", "lost")]
    closed = resolved + [t for t in trades if t.get("outcome") == "end_of_data"]
    gross_profit = sum(t["net_pnl_usd"] for t in closed if t["net_pnl_usd"] > 0)
    gross_loss = sum(t["net_pnl_usd"] for t in closed if t["net_pnl_usd"] < 0)
    long_trades = [t for t in closed if t.get("direction") == "long"]
    short_trades = [t for t in closed if t.get("direction") == "short"]
    return {
        "resolved_trades": len(resolved),
        "gross_profit_usd": round(gross_profit, 6),
        "gross_loss_usd": round(gross_loss, 6),
        "profit_factor": (round(gross_profit / abs(gross_loss), 4)
                          if gross_loss < 0 else None),
        "long_trades": len(long_trades),
        "short_trades": len(short_trades),
        "long_net_pnl_usd": round(sum(t["net_pnl_usd"] for t in long_trades), 6),
        "short_net_pnl_usd": round(sum(t["net_pnl_usd"] for t in short_trades), 6),
    }


def run_walk_forward_windows(
    data: Dict[str, pd.DataFrame],
    config: BacktestConfig,
    symbol: str,
    n_windows: int = 4,
    instrument_profiles: Optional[Dict[str, InstrumentProfile]] = None,
) -> Dict[str, Any]:
    """Genuine multi-window walk-forward evaluator (chronological, disjoint).

    Splits the symbol's frame into ``n_windows`` strictly sequential,
    non-overlapping test segments that together cover the whole frame, and
    runs each segment as a fully independent backtest (fresh engine state:
    no trades, signals, indicators, positions or equity cross windows).

    Design note: the SMC strategy has no fitted parameters, so windows are
    pure evaluation segments - there is no training/fitting and no
    configuration change between windows (an expanding-window re-fit design
    does not apply). The first WARMUP_CANDLES bars of each window provide
    indicator warm-up and generate no trades; this is the documented
    coverage cost of independent windows.

    Aggregate method: P&L and trade counts are summed across windows; win
    rate and profit factor are pooled over all resolved trades in all
    windows; drawdown is reported per window and as max/mean across windows
    (drawdowns are not additive). Poor windows stay individually visible.
    """
    if symbol not in data:
        raise ValueError(f"symbol {symbol!r} not found in data keys: {sorted(data)}")
    if isinstance(n_windows, bool) or not isinstance(n_windows, int) or n_windows < 2:
        raise ValueError(f"n_windows must be an integer >= 2, got {n_windows!r}")
    raw = data[symbol]
    if not isinstance(raw.index, pd.DatetimeIndex):
        raise ValueError("multi-window evaluation requires a DatetimeIndex frame")
    frame = raw if raw.index.is_monotonic_increasing else raw.sort_index()
    if frame.empty:
        raise ValueError(f"frame for {symbol!r} is empty")
    if len(frame) < n_windows * WARMUP_CANDLES:
        raise ValueError(
            f"not enough rows for {n_windows} windows: {len(frame)} bars < "
            f"{n_windows} x {WARMUP_CANDLES} (each window needs at least the "
            "engine warm-up requirement)"
        )

    segment_bounds = [round(i * len(frame) / n_windows) for i in range(n_windows + 1)]
    totals = {"net": 0.0, "trades": 0, "won": 0, "resolved": 0,
              "gross_profit": 0.0, "gross_loss": 0.0}
    windows = []
    for index in range(n_windows):
        start_idx, end_idx = segment_bounds[index], segment_bounds[index + 1]
        segment = frame.iloc[start_idx:end_idx].copy()
        window_config = replace(config, symbols=[symbol], lookback_days=max(
            config.lookback_days,
            math.ceil((segment.index[-1] - segment.index[0]).total_seconds() / 86400.0),
        ))
        report = run_backtest(data={symbol: segment}, config=window_config,
                              instrument_profiles=instrument_profiles)
        summary = report["summary"]
        extras = _window_extras(report["trades"])
        executed = summary["executed_trades"]
        windows.append({
            "window": index + 1,
            "start": _ts(segment.index[0]).isoformat(),
            "end": _ts(segment.index[-1]).isoformat(),
            "bars": len(segment),
            "trades": executed,
            "resolved_trades": extras["resolved_trades"],
            "net_pnl_usd": summary["net_pnl_usd"],
            "avg_trade_pnl_usd": (summary["net_pnl_usd"] / executed) if executed else 0.0,
            "win_rate_percent": summary["win_rate_percent"],
            "profit_factor": extras["profit_factor"],
            "maximum_drawdown_percent": summary["maximum_drawdown_percent"],
            "long_trades": extras["long_trades"],
            "short_trades": extras["short_trades"],
            "long_net_pnl_usd": extras["long_net_pnl_usd"],
            "short_net_pnl_usd": extras["short_net_pnl_usd"],
            "total_fees_usd": summary["total_fees_usd"],
            "config": report["config"],
        })
        totals["net"] += summary["net_pnl_usd"]
        totals["trades"] += executed
        totals["won"] += summary["won_trades"]
        totals["resolved"] += extras["resolved_trades"]
        totals["gross_profit"] += extras["gross_profit_usd"]
        totals["gross_loss"] += extras["gross_loss_usd"]

    drawdowns = [w["maximum_drawdown_percent"] for w in windows]
    worst = min(windows, key=lambda w: w["net_pnl_usd"])
    aggregate = {
        "windows": n_windows,
        "total_bars": len(frame),
        "total_trades": totals["trades"],
        "resolved_trades": totals["resolved"],
        "net_pnl_usd": round(totals["net"], 6),
        "avg_trade_pnl_usd": round(totals["net"] / totals["trades"], 6) if totals["trades"] else 0.0,
        "pooled_win_rate_percent": (totals["won"] / totals["resolved"] * 100.0)
                                    if totals["resolved"] else 0.0,
        "gross_profit_usd": round(totals["gross_profit"], 6),
        "gross_loss_usd": round(totals["gross_loss"], 6),
        "profit_factor": (round(totals["gross_profit"] / abs(totals["gross_loss"]), 4)
                          if totals["gross_loss"] < 0 else None),
        "max_window_drawdown_percent": max(drawdowns) if drawdowns else 0.0,
        "mean_window_drawdown_percent": round(sum(drawdowns) / len(drawdowns), 4) if drawdowns else 0.0,
        "windows_negative": sum(1 for w in windows if w["net_pnl_usd"] < 0),
        "windows_positive": sum(1 for w in windows if w["net_pnl_usd"] > 0),
        "worst_window": worst["window"],
        "aggregation_method": (
            "P&L and trade counts summed across windows; win rate and profit "
            "factor pooled over all resolved trades in all windows; drawdown "
            "reported per window plus max/mean across windows (not additive)."
        ),
    }
    return {
        "symbol": symbol,
        "n_windows": n_windows,
        "windows": windows,
        "aggregate": aggregate,
        "disclaimer": DISCLAIMER,
    }