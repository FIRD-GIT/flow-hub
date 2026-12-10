"""Telegram signal notifier — sends C2 signal notifications via Telegram bot."""
import json
import logging
import threading
from datetime import timezone

import httpx

from app.config import settings
from app.database import SessionLocal
from app.models.signal import Signal

log = logging.getLogger("c2_telegram")

TELEGRAM_API_URL = "https://api.telegram.org/bot{token}/sendMessage"
TIMEOUT = 5


def _signal_reasons(signal: Signal) -> list[str]:
    reasons = signal.reasons
    if isinstance(reasons, str):
        try:
            reasons = json.loads(reasons)
        except json.JSONDecodeError:
            pass

    if isinstance(reasons, list):
        items = [str(reason).strip() for reason in reasons if str(reason).strip()]
    elif reasons:
        items = [str(reasons).strip()]
    else:
        items = []

    if not items and signal.smc_reasons:
        items = [reason.strip() for reason in signal.smc_reasons.split(",") if reason.strip()]
    return items


def format_signal_message(signal: Signal) -> str:
    """Format only values persisted on the signal; never infer size or indicators."""
    side = (signal.signal_type or "").lower()
    if side == "long":
        side_label, side_emoji = "LONG", "🟢"
    elif side == "short":
        side_label, side_emoji = "SHORT", "🔴"
    else:
        side_label, side_emoji = "UNKNOWN SIDE", "⚪"

    lines = [
        f"{side_emoji} {side_label} {signal.symbol} @ {signal.entry:g}",
        "Research alert — no order was placed.",
    ]
    if signal.strategy_name:
        lines.append(f"Strategy: {signal.strategy_name}")
    lines.append(f"Stop: {signal.stop_loss:g}")
    if signal.take_profit is not None:
        lines.append(f"Take profit: {signal.take_profit:g}")

    if signal.confidence is not None:
        confidence = float(signal.confidence)
        if 0.0 <= confidence <= 1.0:
            lines.append(f"Confidence: {round(confidence * 100)}%")

    if signal.timestamp is not None:
        timestamp = signal.timestamp
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        lines.append(f"Time: {timestamp.astimezone(timezone.utc):%Y-%m-%d %H:%M:%S UTC}")

    reasons = _signal_reasons(signal)
    if reasons:
        lines.extend(["", "Reasons:", *(f"• {reason}" for reason in reasons)])
    return "\n".join(lines)


def send_signal_notification(signal_id: int) -> bool:
    """Send a Telegram message describing a newly emitted C2 signal.

    Loads the Signal row from the DB by ID, formats per the spec template,
    POSTs to the Telegram Bot API, and returns True on success, False on
    failure (logs error, does not raise). Runs in a background daemon thread
    so a slow Telegram API does not delay the daemon.
    """
    # Load signal
    db = SessionLocal()
    try:
        signal = db.query(Signal).filter(Signal.id == signal_id).first()
        if signal is None:
            log.warning("telegram_notifier: signal id=%d not found", signal_id)
            return False
    finally:
        db.close()

    token = settings.TELEGRAM_BOT_TOKEN
    chat_id = settings.TELEGRAM_CHAT_ID
    if not token or not chat_id:
        log.info("telegram_notifier: TELEGRAM_BOT_TOKEN or CHAT_ID not set; skipping notification for id=%d", signal_id)
        return False

    message = format_signal_message(signal)

    url = TELEGRAM_API_URL.format(token=token)
    payload = {
        "chat_id": chat_id,
        "text": message,
    }

    try:
        resp = httpx.post(url, json=payload, timeout=TIMEOUT)
        resp.raise_for_status()
        log.info("telegram_notifier: message sent for signal id=%d", signal_id)
        return True
    except httpx.HTTPError as exc:
        status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        log.warning(
            "telegram_notifier: failed to send message for signal id=%d error_type=%s status=%s",
            signal_id,
            type(exc).__name__,
            status_code,
        )
        return False


def send_in_thread(signal_id: int):
    """Fire the notification in a background daemon thread."""
    threading.Thread(target=send_signal_notification, args=(signal_id,), daemon=True).start()
