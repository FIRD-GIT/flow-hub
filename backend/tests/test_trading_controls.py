from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.main import app
from app.models.macro import MacroBrief
from app.models.paper_trade import PaperTrade
from app.routers import algobars, trading
from app.tasks import native_breakout_tasks

client = TestClient(app)
CONTROL_HEADERS = {"X-Paper-Risk-Token": "test-control-token"}


def _macro_brief(db_session, generated_at: datetime, summary: str) -> MacroBrief:
    brief = MacroBrief(
        symbol="XAUUSD",
        bias="neutral",
        regime="mixed",
        status="insufficient_evidence",
        summary=summary,
        evidence=[],
        missing_inputs=[],
        generated_at=generated_at,
        valid_until=generated_at + timedelta(hours=4),
        model="test",
        actionable=False,
    )
    db_session.add(brief)
    db_session.commit()
    return brief


def _paper_trade(db_session) -> PaperTrade:
    trade = PaperTrade(
        strategy_name="native_breakout",
        symbol="XAUUSD",
        side="long",
        requested_entry=100.0,
        actual_fill=100.0,
        requested_stop=90.0,
        requested_target=120.0,
        size=2.0,
        contract_multiplier=3.0,
        risk_pct=0.015,
        risk_amount=30.0,
        macro_bias="bullish",
        timeframe="15m",
        source_setup="breakout",
        status="open",
        commission=1.0,
    )
    db_session.add(trade)
    db_session.commit()
    return trade


def test_macro_scan_requires_control_token_and_returns_refresh_summary(monkeypatch):
    monkeypatch.setattr(trading.settings, "PAPER_RISK_CONFIG_TOKEN", "test-control-token")
    update_sources = AsyncMock(return_value={"cftc": 2, "news_rss": 4})
    generate_briefs = AsyncMock(return_value=6)
    monkeypatch.setattr(trading, "update_macro_sources", update_sources)
    monkeypatch.setattr(trading, "generate_macro_briefs", generate_briefs)

    unauthorized = client.post("/api/trading/macro-scan")
    completed = client.post("/api/trading/macro-scan", headers=CONTROL_HEADERS)

    assert unauthorized.status_code == 401
    assert completed.status_code == 200
    assert completed.json()["source_counts"] == {"cftc": 2, "news_rss": 4}
    assert completed.json()["brief_count"] == 6
    assert completed.json()["status"] == "completed"
    update_sources.assert_awaited_once()
    generate_briefs.assert_awaited_once()


def test_macro_briefs_returns_xauusd_history_in_reverse_chronological_order(db_session):
    now = datetime.now(timezone.utc)
    _macro_brief(db_session, now - timedelta(hours=1), "Older brief")
    _macro_brief(db_session, now, "Latest brief")

    response = client.get("/api/trading/macro-briefs?symbol=xauusd&limit=5")

    assert response.status_code == 200
    assert [brief["summary"] for brief in response.json()] == [
        "Latest brief",
        "Older brief",
    ]


def test_scheduler_status_reports_native_scanner_flag(monkeypatch):
    monkeypatch.setattr(trading.settings, "ENABLE_NATIVE_BREAKOUT_SCANNER", True)

    response = client.get("/api/trading/scheduler-status")

    assert response.status_code == 200
    assert response.json()["native_breakout_enabled"] is True
    assert isinstance(response.json()["jobs"], list)


def test_manual_breakout_scan_requires_token_and_records_manual_trigger(monkeypatch):
    monkeypatch.setattr(trading.settings, "PAPER_RISK_CONFIG_TOKEN", "test-control-token")
    scan = AsyncMock(return_value={"status": "no_signal", "trigger": "manual"})
    monkeypatch.setattr(native_breakout_tasks, "run_native_breakout_scan", scan)

    unauthorized = client.post("/api/trading/native-breakout/run")
    completed = client.post(
        "/api/trading/native-breakout/run",
        headers=CONTROL_HEADERS,
    )

    assert unauthorized.status_code == 401
    assert completed.status_code == 200
    assert completed.json()["status"] == "no_signal"
    scan.assert_awaited_once_with(trigger="manual")


def test_paper_trade_list_and_manual_close_are_authenticated_and_account_for_fees(
    monkeypatch, db_session
):
    monkeypatch.setattr(trading.settings, "PAPER_RISK_CONFIG_TOKEN", "test-control-token")
    trade = _paper_trade(db_session)

    listed = client.get("/api/trading/paper-trades?status=open")
    unauthorized = client.post(
        f"/api/trading/paper-trades/{trade.id}/close",
        json={"exit_price": 110.0},
    )
    closed = client.post(
        f"/api/trading/paper-trades/{trade.id}/close",
        json={"exit_price": 110.0},
        headers=CONTROL_HEADERS,
    )

    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == trade.id
    assert unauthorized.status_code == 401
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    assert closed.json()["exit_reason"] == "manual"
    assert closed.json()["gross_pnl"] == 60.0
    assert closed.json()["net_pnl"] == 59.0


def test_paper_trade_sync_requires_control_token(monkeypatch):
    monkeypatch.setattr(trading.settings, "PAPER_RISK_CONFIG_TOKEN", "test-control-token")
    sync = AsyncMock(return_value={"open_checked": 2, "closed": 1})
    monkeypatch.setattr(trading, "update_open_paper_trades", sync)

    unauthorized = client.post("/api/trading/paper-trades/sync")
    completed = client.post(
        "/api/trading/paper-trades/sync",
        headers=CONTROL_HEADERS,
    )

    assert unauthorized.status_code == 401
    assert completed.status_code == 200
    assert completed.json() == {"open_checked": 2, "closed": 1}
    sync.assert_awaited_once()


def test_telegram_test_requires_control_token_and_reports_delivery(monkeypatch):
    monkeypatch.setattr(algobars.settings, "PAPER_RISK_CONFIG_TOKEN", "test-control-token")
    monkeypatch.setattr(algobars.settings, "TELEGRAM_BOT_TOKEN", "test-bot-token")
    monkeypatch.setattr(algobars.settings, "TELEGRAM_CHAT_ID", "test-chat")
    send_test = lambda: True
    monkeypatch.setattr(algobars, "send_test_notification", send_test)

    unauthorized = client.post("/api/trading/telegram/test")
    completed = client.post(
        "/api/trading/telegram/test",
        headers=CONTROL_HEADERS,
    )

    assert unauthorized.status_code == 401
    assert completed.status_code == 200
    assert completed.json() == {
        "status": "sent",
        "message": "Test alert delivered",
    }
