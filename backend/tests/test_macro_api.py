def test_macro_context_is_read_only_and_returns_empty_state():
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).get("/api/trading/macro-context")

    assert response.status_code == 200
    data = response.json()
    assert data["source_status"] == []
    assert data["observations"] == []
    assert data["calendar_events"] == []
    assert data["briefs"] == []
    assert "do not create trade alerts" in data["note"]
