"""
Trading scan task - runs every 15 minutes (registered in scheduler.py).

Fetches 15m OHLC candles (Kraken for BTCUSD/ETHUSD, Yahoo for XAUUSD/EURUSD),
runs SMC analysis (structure / liquidity / bias), and persists any valid
setup as an alerts-only Signal row so the Trading page can render it.

Alerts-only / paper-trading only: this task computes and records signals and
never places orders, accesses an exchange account, or executes trades.
"""
import logging
from datetime import timedelta

from app.database import SessionLocal
from app.models.activity_log import ActivityLog
from app.models.signal import Signal
from app.services import smc_analysis
from app.services.atr_breakout_strategy import generate_atr_breakout_signal
from app.services.trading_bot import get_ohlc
from app.services.signal_outcome_tracker import update_pending_signal_outcomes
from app.utils.clock import naive_utcnow

logger = logging.getLogger("flow.trading.scan")
SIGNAL_COOLDOWN = timedelta(minutes=15)

# get_ohlc routes BTCUSD/ETHUSD through Kraken and XAUUSD/EURUSD through Yahoo.
# US30 also routes through Yahoo (added for ATR breakout strategy).
SYMBOLS = ["BTCUSD", "ETHUSD", "XAUUSD", "EURUSD", "US30"]


def _to_signal_row(sig: dict) -> Signal:
    """Map an smc_analysis.build_signal() dict onto the Signal model."""
    return Signal(
        symbol=sig["symbol"],
        signal_type=sig["signal_type"],
        entry=sig["entry"],
        stop_loss=sig["stop_loss"],
        take_profit=sig["take_profit"],
        confidence=sig["confidence"],
        timestamp=sig["timestamp"],
        outcome="pending",
        smc_reasons=",".join(sig["smc_reasons"]),
    )


async def run_trading_analysis():
    """Scan all symbols, persist valid setups, log progress and errors."""
    db = SessionLocal()
    scanned: list = []
    created: list = []
    skipped: list = []
    scan_started_at = naive_utcnow()
    logger.info("Trading scan started at %s", scan_started_at.isoformat())

    try:
        db.add(
            ActivityLog(
                agent_id=None,
                action="smc_scan",
                details=f"scan_started symbols={','.join(SYMBOLS)}",
                success=True,
            )
        )
        db.commit()

        for symbol in SYMBOLS:
            try:
                df = await get_ohlc(symbol, "15m")
                if df is None or df.empty or len(df) < 20:
                    logger.warning("No usable 15m data for %s; skipping.", symbol)
                    skipped.append(f"{symbol}:no_data")
                    continue
                logger.info("Data fetched for %s: %d 15m candles", symbol, len(df))

                                # Use ATR breakout strategy for US30, SMC analysis for others
                if symbol == "US30":
                    # ATR breakout parameters from successful backtest config:
                    # atr_breakout_1h_us30: atr_period 14, atr_stop_mult 2.0, r_multiple 2.0,
                    # trend_filter true, trend_ema_period 50, trend_lookback 20,
                    # trend_momentum_period 10, trend_chop_threshold 0.3
                    sig = generate_atr_breakout_signal(
                        symbol,
                        df,
                        atr_period=14,
                        atr_stop_mult=2.0,
                        r_multiple=2.0,
                        lookback=20,
                        trend_filter=True,
                        trend_ema_period=50,
                        trend_momentum_period=10,
                        trend_chop_threshold=0.3,
                    )
                    if sig is None:
                        logger.info("No ATR breakout setup for %s", symbol)
                        skipped.append(f"{symbol}:no_setup")
                        continue
                else:
                    # SMC analysis for BTCUSD, ETHUSD, XAUUSD, EURUSD
                    structure = smc_analysis.analyze_structure(df)
                    liquidity = smc_analysis.analyze_liquidity(df)
                    bias = smc_analysis.compute_bias(structure, liquidity)
                    scanned.append(symbol)

                    sig = smc_analysis.build_signal(
                        symbol,
                        df,
                        structure,
                        liquidity,
                        bias,
                        current_price=float(df["close"].iloc[-1]),
                    )
                    if sig is None:
                        logger.info("No valid setup for %s (bias=%s)", symbol, bias)
                        skipped.append(f"{symbol}:no_setup")
                        continue

                cooldown_cutoff = naive_utcnow() - SIGNAL_COOLDOWN
                latest_signal = (
                    db.query(Signal)
                    .filter(Signal.symbol == symbol)
                    .order_by(Signal.timestamp.desc())
                    .first()
                )
                if (
                    latest_signal is not None
                    and latest_signal.outcome == "pending"
                    and latest_signal.timestamp >= cooldown_cutoff
                ):
                    logger.info(
                        "Skipping signal for %s: pending signal %s is within the "
                        "%s cooldown window.",
                        symbol,
                        latest_signal.id,
                        SIGNAL_COOLDOWN,
                    )
                    skipped.append(f"{symbol}:pending_cooldown")
                    continue

                db.add(_to_signal_row(sig))
                db.commit()
                created.append(symbol)
                logger.info(
                    "Signal created: %s %s @ %s (SL %s / TP %s)",
                    symbol, sig["signal_type"], sig["entry"],
                    sig["stop_loss"], sig["take_profit"],
                )

                try:
                    db.add(
                        ActivityLog(
                            agent_id=None,
                            action="smc_signal",
                            details=(
                                f"{symbol} {sig['signal_type']} @ {sig['entry']:.2f} "
                                f"(confidence {sig['confidence']})"
                            ),
                            success=True,
                        )
                    )
                    db.commit()
                except Exception:
                    db.rollback()
                    logger.exception("Failed to write smc_signal activity log")

            except Exception:
                db.rollback()
                skipped.append(f"{symbol}:error")
                logger.exception("Error analyzing %s", symbol)

        summary = (
            f"scan_complete symbols_scanned={len(scanned)} "
            f"signals_created={len(created)} signals_skipped={len(skipped)} "
            f"created={','.join(created) or '<none>'} "
            f"skipped={','.join(skipped) or '<none>'}"
        )
        logger.info(
            "Trading scan complete: symbols_scanned=%d signals_created=%d "
            "signals_skipped=%d",
            len(scanned), len(created), len(skipped),
        )
        db.add(ActivityLog(agent_id=None, action="smc_scan", details=summary, success=True))
        db.commit()

        outcome_summary = await update_pending_signal_outcomes(db)
        db.add(
            ActivityLog(
                agent_id=None,
                action="signal_outcome_check",
                details=" ".join(f"{key}={value}" for key, value in outcome_summary.items()),
                success=outcome_summary["errors"] == 0,
            )
        )
        db.commit()

    except Exception:
        db.rollback()
        logger.exception("Trading scan aborted")

    finally:
        db.close()
