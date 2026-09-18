"""
FLOW AI API tests
"""


def test_query_flow():
    """The /chat endpoint (with data intent) should return 200 with data."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.post("/api/flow/chat", json={
        "message": "gold signal?",
        "user_id": "test",
    })
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
    assert "ai_status" in data
    assert data["ai_status"] in {"ok", "rate_limited", "unavailable"}


def test_flow_history():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.get("/api/flow/history")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
