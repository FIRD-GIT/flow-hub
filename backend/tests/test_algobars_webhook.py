from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.macro import MacroBrief
from app.models.paper_risk_config import PaperRiskConfig
from app.models.paper_trade import PaperTrade
from app.routers import algobars
from app.services import paper_trade_manager


client = TestClient(app)
WEBHOOK_HEADERS = {"X-FlowHub-Webhook-Secret": "test-webhook-secret"}
RISK_HEADERS = {"X-Paper-Risk-Token": "test-risk-token"}


def add_macro_brief(
    db,
    *,
    symbol="XAUUSD",
    bias="bullish",
    status="watch",
    valid_until=None,
):
    now = datetime.now(timezone.utc)
    brief = MacroBrief(
        symbol=symbol,
        bias=bias,
        regime="risk_on",
        status=status,
        summary="Test macro context",
        evidence=[],
        missing_inputs=[],
        generated_at=now,
        valid_until=valid_until or now + timedelta(hours=4),
        model="test",
        actionable=False,
    )
    db.add(brief)
    db.commit()
    return brief


def payload(**updates):
    data = {
        "symbol": "XAUUSD",
        "direction": "BUY",
        "price": 100.0,
        "stop_loss": 95.0,
        "timeframe": "15m",
        "setup": "breakout",
    }
    data.update(updates)
    return data


def setup_webhook(monkeypatch):
    monkeypatch.setattr(algobars.settings, "ALGOBARS_WEBHOOK_SECRET", "test-webhook-secret")
    monkeypatch.setattr(algobars.settings, "PAPER_RISK_CONFIG_TOKEN", "test-risk-token")
    monkeypatch.setattr(algobars.settings, "PAPER_RISK_PCT", 0.015)
    monkeypatch.setattr(algobars.settings, "PAPER_STARTING_BALANCE", 10000.0)
    monkeypatch.setattr(algobars.settings, "MAX_DAILY_LOSSES", 1)
    monkeypatch.setattr(algobars.settings, "PAPER_DEFAULT_CONTRACT_MULTIPLIER", 1.0)
    monkeypatch.setattr(algobars, "send_paper_trade_in_thread", lambda _id: None)


def test_webhook_requires_configured_secret(monkeypatch):
    monkeypatch.setattr(algobars.settings, "ALGOBARS_WEBHOOK_SECRET", "")
    response = client.post("/api/trading/algobars-webhook", json=payload())
    assert response.status_code == 503


def test_webhook_rejects_missing_or_directionally_invalid_stop(monkeypatch):
    setup_webhook(monkeypatch)
    missing = client.post(
        "/api/trading/algobars-webhook",
        json=payload(stop_loss=None),
        headers=WEBHOOK_HEADERS,
    )
    wrong_side = client.post(
        "/api/trading/algobars-webhook",
        json=payload(stop_loss=101.0),
        headers=WEBHOOK_HEADERS,
    )
    assert missing.status_code == 422
    assert wrong_side.status_code == 422


def test_webhook_rejects_unavailable_yahoo_four_hour_outcomes(monkeypatch):
    setup_webhook(monkeypatch)
    response = client.post(
        "/api/trading/algobars-webhook",
        json=payload(timeframe="4h"),
        headers=WEBHOOK_HEADERS,
    )
    assert response.status_code == 422


def test_aligned_webhook_creates_idempotent_paper_trade(monkeypatch, db_session):
    setup_webhook(monkeypatch)
    add_macro_brief(db_session)

    request_payload = payload(event_id="event-1")
    created = client.post(
        "/api/trading/algobars-webhook",
        json=request_payload,
        headers=WEBHOOK_HEADERS,
    )
    duplicate = client.post(
        "/api/trading/algobars-webhook",
        json=request_payload,
        headers=WEBHOOK_HEADERS,
    )

    assert created.status_code == 202
    assert created.json()["status"] == "paper_trade_recorded"
    assert created.json()["take_profit"] == 110.0
    assert created.json()["risk_pct"] == 0.015
    assert created.json()["size"] == 30.0
    assert created.json()["risk_amount"] == 150.0
    assert created.json()["prop_eligible"] is True
    assert duplicate.json()["status"] == "duplicate"
    assert duplicate.json()["paper_trade_id"] == created.json()["paper_trade_id"]

    trades = db_session.query(PaperTrade).all()
    assert len(trades) == 1
    assert trades[0].status == "open"
    assert trades[0].macro_bias == "bullish"
    assert trades[0].prop_tag == "TAKE TRADE"
    assert db_session.query(PaperRiskConfig).count() == 1


def test_misaligned_macro_filters_without_trade(monkeypatch, db_session):
    setup_webhook(monkeypatch)
    add_macro_brief(db_session, bias="bearish")

    response = client.post(
        "/api/trading/algobars-webhook",
        json=payload(),
        headers=WEBHOOK_HEADERS,
    )

    assert response.status_code == 202
    assert response.json()["status"] == "filtered"
    assert db_session.query(PaperTrade).count() == 0


def test_stale_macro_filters_without_trade(monkeypatch, db_session):
    setup_webhook(monkeypatch)
    add_macro_brief(
        db_session,
        valid_until=datetime.now(timezone.utc) - timedelta(seconds=1),
    )

    response = client.post(
        "/api/trading/algobars-webhook",
        json=payload(),
        headers=WEBHOOK_HEADERS,
    )

    assert response.status_code == 202
    assert response.json()["status"] == "filtered"
    assert db_session.query(PaperTrade).count() == 0


def test_explicit_size_reports_actual_risk_and_respects_maximum(monkeypatch, db_session):
    setup_webhook(monkeypatch)
    add_macro_brief(db_session)

    accepted = client.post(
        "/api/trading/algobars-webhook",
        json=payload(event_id="small-override", size=2),
        headers=WEBHOOK_HEADERS,
    )
    rejected = client.post(
        "/api/trading/algobars-webhook",
        json=payload(event_id="large-override", size=100),
        headers=WEBHOOK_HEADERS,
    )

    assert accepted.status_code == 202
    assert accepted.json()["risk_pct"] == 0.001
    assert accepted.json()["risk_amount"] == 10.0
    assert rejected.status_code == 422
    assert db_session.query(PaperTrade).count() == 1


def test_risk_config_is_authenticated_and_persisted(monkeypatch):
    setup_webhook(monkeypatch)
    assert client.get("/api/trading/risk-config").status_code == 401

    initial = client.get("/api/trading/risk-config", headers=RISK_HEADERS)
    assert initial.status_code == 200
    assert initial.json()["risk_pct"] == 0.015
    assert initial.json()["starting_balance"] == 10000.0
    assert initial.json()["max_daily_losses"] == 1

    updated = client.patch(
        "/api/trading/risk-config",
        headers=RISK_HEADERS,
        json={"risk_pct": 0.02, "starting_balance": 12500, "max_daily_losses": 2},
    )
    assert updated.status_code == 200
    assert updated.json()["risk_pct"] == 0.02
    assert updated.json()["starting_balance"] == 12500.0
    assert updated.json()["max_daily_losses"] == 2

    invalid = client.patch(
        "/api/trading/risk-config",
        headers=RISK_HEADERS,
        json={"risk_pct": 0.03},
    )
    null_value = client.patch(
        "/api/trading/risk-config",
        headers=RISK_HEADERS,
        json={"risk_pct": None},
    )
    assert invalid.status_code == null_value.status_code == 422


def test_paper_trade_after_daily_loss_is_still_logged_as_data_only(monkeypatch, db_session):
    setup_webhook(monkeypatch)
    add_macro_brief(db_session)
    db_session.add(
        PaperTrade(
            strategy_name="previous",
            symbol="XAUUSD",
            side="long",
            requested_entry=100,
            requested_stop=95,
            size=1,
            status="closed",
            exit_timestamp=datetime.now(timezone.utc).replace(tzinfo=None),
            net_pnl=-5,
        )
    )
    db_session.commit()

    response = client.post(
        "/api/trading/algobars-webhook",
        json=payload(event_id="after-loss"),
        headers=WEBHOOK_HEADERS,
    )

    assert response.status_code == 202
    assert response.json()["status"] == "paper_trade_recorded"
    assert response.json()["prop_eligible"] is False
    assert response.json()["prop_tag"] == "PAPER DATA ONLY — DAILY PROP LOSS LIMIT REACHED"
    assert db_session.query(PaperTrade).filter(PaperTrade.status == "open").count() == 1


@pytest.mark.asyncio
async def test_paper_trade_closes_conservatively_when_stop_and_target_hit(monkeypatch, db_session):
    fill_time = datetime(2026, 12, 9, 12, 0)
    trade = PaperTrade(
        strategy_name="test",
        symbol="XAUUSD",
        side="long",
        requested_entry=100,
        requested_stop=95,
        requested_target=110,
        actual_fill=100,
        fill_timestamp=fill_time,
        size=1,
        contract_multiplier=1,
        status="open",
    )
    db_session.add(trade)
    db_session.commit()

    candles = pd.DataFrame(
        [{"open": 100, "high": 112, "low": 94, "close": 105, "volume": 1}],
        index=[pd.Timestamp(fill_time + timedelta(minutes=15))],
    )

    async def get_candles(_symbol, _timeframe):
        return candles

    monkeypatch.setattr(paper_trade_manager, "get_ohlc", get_candles)
    result = await paper_trade_manager.update_open_paper_trades(db_session)
    assert result == {"open_checked": 1, "closed": 1}
    db_session.refresh(trade)
    assert trade.status == "closed"
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_price == 95.0
    assert trade.net_pnl == -5.0
