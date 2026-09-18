"""
Health API tests
"""

def test_get_health():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
