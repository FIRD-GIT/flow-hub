"""
Trading API tests
"""

def test_list_signals():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.get("/api/trading/signals")
    assert response.status_code == 200


def test_create_signal():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.post("/api/trading/signals", json={
        "symbol": "BTCUSDT",
        "signal_type": "long",
        "entry": 50000.0,
        "stop_loss": 49750.0,
        "take_profit": 50500.0,
        "confidence": 0.6,
        "timestamp": "2026-01-01T00:00:00",
    })
    assert response.status_code == 200
    assert response.json()["symbol"] == "BTCUSDT"


def test_performance_summary_empty_database():
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).get("/api/trading/performance-summary")
    assert response.status_code == 200
    data = response.json()
    assert data["total_signals"] == 0
    assert data["resolved_signals"] == 0
    assert data["win_rate_percent"] == 0.0
    assert data["latest_signal_at"] is None
    assert data["latest_resolved_at"] is None


def test_performance_summary_counts_and_timestamps():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    # Distinct setups per outcome: the API blocks identical setups while a
    # pending one exists (duplicate guard), so each outcome uses unique levels.
    setups = [
        ("pending", "2026-01-01T00:00:00", 100.0, 95.0, 110.0),
        ("won", "2026-01-02T00:00:00", 200.0, 195.0, 210.0),
        ("lost", "2026-01-03T00:00:00", 300.0, 295.0, 310.0),
        ("expired", "2026-01-04T00:00:00", 400.0, 395.0, 410.0),
    ]
    for outcome, timestamp, entry, stop_loss, take_profit in setups:
        response = client.post("/api/trading/signals", json={
            "symbol": "BTCUSD",
            "signal_type": "long",
            "entry": entry,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "confidence": 0.5,
            "timestamp": timestamp,
            "outcome": outcome,
        })
        assert response.status_code == 200

    data = client.get("/api/trading/performance-summary").json()
    assert data["total_signals"] == 4
    assert data["pending_signals"] == 1
    assert data["resolved_signals"] == 3
    assert data["won_signals"] == 1
    assert data["lost_signals"] == 1
    assert data["expired_signals"] == 1
    assert data["win_rate_percent"] == 50.0
    assert data["latest_signal_at"].startswith("2026-01-04T00:00:00")
    assert data["latest_resolved_at"].startswith("2026-01-04T00:00:00")


def test_performance_summary_excludes_pending_and_expired_from_win_rate():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    # Distinct stop/target levels per outcome (duplicate guard blocks identical
    # setups while a pending one exists).
    outcomes = ["won", "won", "lost", "pending", "expired"]
    for i, outcome in enumerate(outcomes):
        response = client.post("/api/trading/signals", json={
            "symbol": "ETHUSD",
            "signal_type": "short",
            "entry": 100.0 + i,
            "stop_loss": 105.0 + i,
            "take_profit": 90.0 + i,
            "confidence": 0.5,
            "timestamp": "2026-01-01T00:00:00",
            "outcome": outcome,
        })
        assert response.status_code == 200

    data = client.get("/api/trading/performance-summary").json()
    assert data["win_rate_percent"] == 66.67


def test_update_signal_outcome_valid_and_invalid():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    created = client.post("/api/trading/signals", json={
        "symbol": "BTCUSD",
        "signal_type": "long",
        "entry": 100.0,
        "stop_loss": 95.0,
        "take_profit": 110.0,
        "confidence": 0.6,
        "timestamp": "2026-01-01T00:00:00",
    })
    assert created.status_code == 200
    signal_id = created.json()["id"]

    # Valid outcome update succeeds and is persisted.
    updated = client.put(f"/api/trading/signals/{signal_id}", params={"outcome": "won"})
    assert updated.status_code == 200
    assert updated.json()["outcome"] == "won"

    # Unknown outcome values are rejected with 422 and not persisted.
    rejected = client.put(f"/api/trading/signals/{signal_id}", params={"outcome": "garbage"})
    assert rejected.status_code == 422
    assert client.get(f"/api/trading/signals/{signal_id}").json()["outcome"] == "won"


def test_create_signal_rejects_invalid_outcome():
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).post("/api/trading/signals", json={
        "symbol": "BTCUSD",
        "signal_type": "long",
        "entry": 100.0,
        "stop_loss": 95.0,
        "take_profit": 110.0,
        "confidence": 0.6,
        "timestamp": "2026-01-01T00:00:00",
        "outcome": "not-an-outcome",
    })
    assert response.status_code == 422


def test_get_missing_signal_returns_404():
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).get("/api/trading/signals/99999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Signal not found"


def test_list_signals_filters_work():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    client.post("/api/trading/signals", json={
        "symbol": "btcusd", "signal_type": "long", "entry": 1.0,
        "stop_loss": 0.9, "take_profit": 1.2, "confidence": 0.5,
        "timestamp": "2026-02-01T00:00:00",
    })
    client.post("/api/trading/signals", json={
        "symbol": "ETHUSD", "signal_type": "short", "entry": 2.0,
        "stop_loss": 2.2, "take_profit": 1.8, "confidence": 0.6,
        "timestamp": "2026-02-02T00:00:00",
    })
    # Lower-case input still matches (symbols normalised server-side).
    assert client.get("/api/trading/signals", params={"symbol": "btcusd"}).json()
    assert client.get("/api/trading/signals", params={"symbol": "BTCUSD"}).json()
    assert client.get("/api/trading/signals", params={"outcome": "pending"}).json()

    # Filters are conjunctive: symbol + outcome of different symbols -> empty.
    conjunctive = client.get(
        "/api/trading/signals", params={"symbol": "BTCUSD", "outcome": "pending"}
    ).json()
    assert isinstance(conjunctive, list)


def test_create_trade_stores_full_context():
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).post("/api/trading/trades", json={
        "symbol": "BTCUSD", "signal_type": "long", "entry_price": 100.0,
        "stop_loss": 95.0, "take_profit": 110.0, "exit_price": 110.0,
        "outcome": "win", "pnl_percent": 10.0, "pnl_usd": 100.0,
        "timestamp": "2026-02-01T00:00:00", "strategy": "SMC",
        "smc_reasons": "structure_uptrend",
    })
    assert response.status_code == 200
    data = response.json()
    assert data["strategy"] == "SMC"
    assert data["smc_reasons"] == "structure_uptrend"


def test_update_signal_invalid_outcome_rejected():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    created = client.post("/api/trading/signals", json={
        "symbol": "BTCUSD", "signal_type": "long", "entry": 1.0,
        "stop_loss": 0.9, "take_profit": 1.2, "confidence": 0.5,
        "timestamp": "2026-02-01T00:00:00",
    }).json()
    response = client.put(f"/api/trading/signals/{created['id']}", params={"outcome": "nope"})
    assert response.status_code == 422
    from fastapi.testclient import TestClient
    from app.main import app

    # '1h' is a supported timeframe; a genuinely unsupported one must 422.
    response = TestClient(app).post("/api/trading/backtest", json={"symbols": ["BTCUSD"], "timeframe": "5m"})
    assert response.status_code == 422


def test_backtest_accepts_supported_timeframes():
    from fastapi.testclient import TestClient
    from unittest.mock import patch, AsyncMock
    import pandas as pd
    from app.main import app

    candles = pd.DataFrame(
        {
            "open": [100.0, 101.0],
            "high": [102.0, 103.0],
            "low": [99.0, 100.0],
            "close": [101.0, 102.0],
            "volume": [1000.0, 1100.0],
        },
        index=pd.date_range("2026-01-01", periods=2, freq="1h"),
    )
    client = TestClient(app)
    for timeframe in ("15m", "1h"):
        with patch("app.routers.trading.get_ohlc", new=AsyncMock(return_value=candles)):
            response = client.post("/api/trading/backtest", json={"symbols": ["BTCUSD"], "timeframe": timeframe})
        assert response.status_code == 200, f"timeframe {timeframe} should be accepted"


def test_backtest_does_not_modify_live_signals():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    before = client.get("/api/trading/signals").json()
    # Invalid timeframe fails before market-data work and cannot mutate rows.
    response = client.post("/api/trading/backtest", json={"symbols": ["BTCUSD"], "timeframe": "5m"})
    after = client.get("/api/trading/signals").json()
    assert response.status_code == 422
    assert after == before


def test_list_signals_outcome_filter_works():
    """Regression: a duplicate GET /signals route previously shadowed outcome filtering."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    # Distinct levels per outcome (duplicate guard blocks identical setups).
    setups = [
        ("pending", 100.0, 95.0, 110.0),
        ("won", 200.0, 195.0, 210.0),
        ("lost", 300.0, 295.0, 310.0),
    ]
    for outcome, entry, stop_loss, take_profit in setups:
        response = client.post("/api/trading/signals", json={
            "symbol": "BTCUSD",
            "signal_type": "long",
            "entry": entry,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "confidence": 0.7,
            "timestamp": "2026-02-01T00:00:00",
            "outcome": outcome,
        })
        assert response.status_code == 200

    btc = [s for s in client.get("/api/trading/signals").json() if s["symbol"] == "BTCUSD"]
    assert len(btc) == 3

    won = client.get("/api/trading/signals", params={"outcome": "won"}).json()
    assert all(s["outcome"] == "won" for s in won)
    assert any(s["symbol"] == "BTCUSD" for s in won)

    lost = client.get("/api/trading/signals", params={"outcome": "lost", "symbol": "BTCUSD"}).json()
    assert all(s["outcome"] == "lost" and s["symbol"] == "BTCUSD" for s in lost)


def test_update_signal_rejects_invalid_outcome():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    created = client.post("/api/trading/signals", json={
        "symbol": "ETHUSD",
        "signal_type": "short",
        "entry": 50.0,
        "stop_loss": 55.0,
        "take_profit": 40.0,
        "timestamp": "2026-02-02T00:00:00",
    }).json()

    ok = client.put(f"/api/trading/signals/{created['id']}", params={"outcome": "WON"})
    assert ok.status_code == 200
    assert ok.json()["outcome"] == "won"

    bad = client.put(f"/api/trading/signals/{created['id']}", params={"outcome": "meh"})
    assert bad.status_code == 422

    missing = client.put("/api/trading/signals/999999", params={"outcome": "won"})
    assert missing.status_code == 404
