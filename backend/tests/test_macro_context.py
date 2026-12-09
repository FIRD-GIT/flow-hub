from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_macro_context_returns_empty_research_context():
    response = client.get("/api/trading/macro-context")

    assert response.status_code == 200
    body = response.json()
    assert body["source_status"] == []
    assert body["observations"] == []
    assert body["calendar_events"] == []
    assert body["briefs"] == []
    assert "do not create trade alerts" in body["note"]
