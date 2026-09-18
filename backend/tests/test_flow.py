"""FLOW chat API tests."""


def test_chat_data_intent_no_llm():
    """Pure data requests should be answered without the LLM."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.post(
        "/api/flow/chat",
        json={"message": "List new jobs", "user_id": "test"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["intent"] == "jobs"
    assert "data" in data
    assert data["ai_status"] in {"ok", "rate_limited", "unavailable"}


def test_chat_history():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.get("/api/flow/history")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_ai_status():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.get("/api/flow/ai-status")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data