"""
Risk Engine Tests
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import Base, get_db
from app.utils.clock import naive_utcnow


@pytest.fixture
def risk_test_client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'risk-engine.db'}",
        connect_args={"check_same_thread": False},
    )
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    Base.metadata.create_all(bind=engine)
    try:
        yield TestClient(app)
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override
        engine.dispose()


def test_daily_loss_limit_blocks_new_trades(risk_test_client):
    client = risk_test_client
    seeded = client.post("/api/trading/trades", json={
        "symbol": "BTCUSD",
        "signal_type": "long",
        "entry_price": 100,
        "stop_loss": 99,
        "take_profit": 102,
        "timestamp": naive_utcnow().isoformat(),
        "outcome": "loss",
        "pnl_usd": -250,
    })
    assert seeded.status_code == 200
    response = client.post("/api/trading/risk-check", json={
        "symbol": "ETHUSD",
        "proposed_risk_percent": 0.5,
        "equity_usd": 10000,
    })
    assert response.status_code == 200
    data = response.json()
    assert data["reason"] == "daily_loss_limit_exceeded"
    assert data["allowed"] is False


def test_concurrent_risk_limit_blocks_new_trades(risk_test_client):
    client = risk_test_client
    response = client.post("/api/trading/risk-check", json={
        "symbol": "ETHUSD",
        "proposed_risk_percent": 0.5,
        "equity_usd": 10000,
        "current_allocated_risk_percent": 1.8,
    })
    assert response.status_code == 200
    data = response.json()
    assert data["reason"] == "max_concurrent_open_risk_exceeded"
    assert data["allowed"] is False


def test_max_open_positions_per_symbol_blocks(risk_test_client):
    client = risk_test_client
    now = naive_utcnow().isoformat()
    seeded = client.post("/api/trading/trades", json={
        "symbol": "BTCUSD",
        "signal_type": "long",
        "entry_price": 100,
        "stop_loss": 99,
        "take_profit": 102,
        "timestamp": now,
        "outcome": None,
    })
    assert seeded.status_code == 200
    response = client.post("/api/trading/risk-check", json={
        "symbol": "BTCUSD",
        "proposed_risk_percent": 0.5,
        "equity_usd": 10000,
    })
    assert response.status_code == 200
    data = response.json()
    assert data["reason"] == "max_open_positions_per_symbol_exceeded"
    assert data["allowed"] is False


def test_risk_check_passes_when_no_limits_exceeded(risk_test_client):
    client = risk_test_client
    response = client.post("/api/trading/risk-check", json={
        "symbol": "ETHUSD",
        "proposed_risk_percent": 0.5,
        "equity_usd": 10000,
    })
    assert response.status_code == 200
    data = response.json()
    assert data["reason"] == "risk_check_passed"
    assert data["allowed"] is True


def test_invalid_risk_input_rejected(risk_test_client):
    client = risk_test_client
    response = client.post("/api/trading/risk-check", json={
        "symbol": "ETHUSD",
        "proposed_risk_percent": 0,
        "equity_usd": 10000,
    })
    assert response.status_code == 422


def test_backtest_does_not_modify_risk_state(risk_test_client):
    client = risk_test_client
    before = client.get("/api/trading/trades").json()
    count_before = len(before)
    response = client.post("/api/trading/backtest", json={
        "symbols": ["BTCUSD"],
        "timeframe": "15m",
        "lookback_days": 7,
        "initial_capital": 10000,
        "risk_per_trade_percent": 0.5,
        "max_total_risk_percent": 2.0,
        "signal_expiry_hours": 24,
        "fee_percent_per_side": 0.10,
        "slippage_percent_per_side": 0.05,
    })
    after = client.get("/api/trading/trades").json()
    count_after = len(after)
    assert response.status_code == 200
    assert count_after == count_before
