"""
Agent API tests
"""

def test_list_agents():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.get("/api/agents")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_create_agent():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.post("/api/agents", json={
        "name": "Test Agent",
        "type": "specialist",
        "department": "trading",
    })
    assert response.status_code == 200
    assert response.json()["name"] == "Test Agent"


def test_delete_agent_preserves_activity_log_audit_trail():
    """Deleting an agent must detach its activity logs, not break the FK."""
    from fastapi.testclient import TestClient
    from app.main import app
    from tests.conftest import TestingSessionLocal
    from app.models.activity_log import ActivityLog
    from app.models.agent import Agent

    client = TestClient(app)
    created = client.post("/api/agents", json={
        "name": "Deletable Agent",
        "type": "specialist",
        "department": "trading",
    })
    assert created.status_code == 200
    agent_id = created.json()["id"]

    # Add an activity log that references the agent.
    with TestingSessionLocal() as session:
        session.add(ActivityLog(agent_id=agent_id, action="agent_test", details="before delete"))
        session.commit()

    response = client.delete(f"/api/agents/{agent_id}")
    assert response.status_code == 200
    assert response.json()["message"] == "Agent deleted"

    # The agent is gone but the audit row survives, detached from the agent.
    with TestingSessionLocal() as session:
        assert session.query(Agent).filter(Agent.id == agent_id).first() is None
        log = (
            session.query(ActivityLog)
            .filter(ActivityLog.action == "agent_test")
            .order_by(ActivityLog.id.desc())
            .first()
        )
        assert log is not None
        assert log.agent_id is None
        session.rollback()


def test_delete_missing_agent_returns_404():
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).delete("/api/agents/99999")
    assert response.status_code == 404