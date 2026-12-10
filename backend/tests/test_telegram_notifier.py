from datetime import datetime

import httpx

from app.models.paper_trade import PaperTrade
from app.models.signal import Signal
from app.services import telegram_notifier


def make_signal(**overrides):
    values = {
        "id": 7,
        "symbol": "XAUUSD",
        "signal_type": "long",
        "entry": 2350.5,
        "stop_loss": 2345.0,
        "take_profit": 2360.0,
        "confidence": 0.75,
        "strategy_name": "MacroTrend",
        "reasons": ["macro bias aligned", "technical breakout confirmed"],
        "timestamp": datetime(2026, 12, 9, 12, 30),
    }
    values.update(overrides)
    return Signal(**values)


def test_format_signal_message_uses_persisted_values_only():
    message = telegram_notifier.format_signal_message(make_signal())

    assert "LONG XAUUSD @ 2350.5" in message
    assert "Research alert — no order was placed." in message
    assert "Strategy: MacroTrend" in message
    assert "Stop: 2345" in message
    assert "Take profit: 2360" in message
    assert "Confidence: 75%" in message
    assert "macro bias aligned" in message
    assert "2026-12-09 12:30:00 UTC" in message
    assert "Z-score" not in message
    assert "Size:" not in message
    assert "C2 Momentum" not in message


def test_format_signal_message_omits_unavailable_optional_values():
    message = telegram_notifier.format_signal_message(
        make_signal(take_profit=None, confidence=None, strategy_name=None, reasons=None)
    )

    assert "Take profit:" not in message
    assert "Confidence:" not in message
    assert "Strategy:" not in message
    assert "Reasons:" not in message


def test_format_paper_trade_message_is_explicitly_simulated():
    trade = PaperTrade(
        symbol="XAUUSD",
        side="long",
        requested_entry=100,
        requested_stop=95,
        requested_target=110,
        size=30,
        contract_multiplier=1,
        risk_pct=0.015,
        risk_amount=150,
        macro_bias="bullish",
        timeframe="15m",
        source_setup="breakout",
        prop_eligible=False,
        prop_tag="PAPER DATA ONLY — DAILY PROP LOSS LIMIT REACHED",
    )

    message = telegram_notifier.format_paper_trade_message(trade)

    assert "PAPER LONG XAUUSD" in message
    assert "PAPER ONLY — no live order was placed." in message
    assert "Size: 30 paper units" in message
    assert "Estimated account risk: 1.50%" in message
    assert "Estimated stop risk: 150.00" in message
    assert "PAPER DATA ONLY — DAILY PROP LOSS LIMIT REACHED" in message


def test_send_signal_notification_uses_plain_text_and_does_not_log_bot_token(
    monkeypatch, caplog
):
    token = "test-bot-token"
    signal = make_signal(reasons=["<b>untrusted text</b>"])

    class Query:
        def filter(self, _condition):
            return self

        def first(self):
            return signal

    class Database:
        def query(self, _model):
            return Query()

        def close(self):
            pass

    monkeypatch.setattr(telegram_notifier, "SessionLocal", Database)
    monkeypatch.setattr(telegram_notifier.settings, "TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setattr(telegram_notifier.settings, "TELEGRAM_CHAT_ID", "test-chat")
    calls = []

    def failed_post(url, *, json, timeout):
        calls.append((url, json, timeout))
        raise httpx.TimeoutException(f"request failed for {url}")

    monkeypatch.setattr(telegram_notifier.httpx, "post", failed_post)

    assert not telegram_notifier.send_signal_notification(signal.id)
    assert len(calls) == 1
    assert calls[0][1]["text"].find("<b>untrusted text</b>") >= 0
    assert "parse_mode" not in calls[0][1]
    assert token not in caplog.text
