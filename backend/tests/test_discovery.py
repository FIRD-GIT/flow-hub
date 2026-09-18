"""Job Discovery Inbox tests. All external HTTP is mocked."""
import pytest
from unittest.mock import AsyncMock, patch

from tests.conftest import client  # shared TestClient + DB fixture from conftest


def test_list_opportunities_empty():
    response = client.get("/api/discovery/opportunities")
    assert response.status_code == 200
    assert response.json() == []


def test_refresh_uses_allowlisted_sources():
    with patch("app.routers.discovery.refresh_from_configured_sources", new_callable=AsyncMock) as mock_refresh:
        mock_refresh.return_value = {"fetched": 2, "inserted": 1, "skipped_existing": 0, "skipped_no_match": 1, "malformed": 0, "boards": 1}
        response = client.post("/api/discovery/refresh")
        assert response.status_code == 200
        data = response.json()
        assert data["fetched"] == 2
        assert data["inserted"] == 1
        mock_refresh.assert_called_once()


def test_sources_endpoint():
    response = client.get("/api/discovery/sources")
    assert response.status_code == 200
    data = response.json()
    assert "greenhouse_boards" in data
    assert "greenhouse_count" in data


def test_get_opportunity_not_found():
    response = client.get("/api/discovery/opportunities/999")
    assert response.status_code == 404


def _make_opp(**kw):
    from tests.conftest import TestingSessionLocal
    db = TestingSessionLocal()
    try:
        from app.models.opportunity import Opportunity
        opp = Opportunity(**kw)
        db.add(opp)
        db.commit()
        db.refresh(opp)
        return opp.id
    finally:
        db.close()


def test_update_opportunity_status():
    opp_id = _make_opp(company="TestCorp", title="Graduate Software Engineer", url="https://example.com/jobs/1001", source="greenhouse", external_id="1001", location="London", status="new", match_reason="title keyword: graduate")
    response = client.patch(f"/api/discovery/opportunities/{opp_id}", json={"status": "saved"})
    assert response.status_code == 200
    assert response.json()["status"] == "saved"


def test_update_opportunity_invalid_status():
    opp_id = _make_opp(company="TestCorp2", title="Graduate Software Engineer", url="https://example.com/jobs/1002", source="greenhouse", external_id="1002", location="London", status="new", match_reason="title keyword: graduate")
    response = client.patch(f"/api/discovery/opportunities/{opp_id}", json={"status": "bogus"})
    assert response.status_code == 422


def test_convert_opportunity():
    opp_id = _make_opp(company="TestCorp3", title="Graduate Software Engineer", url="https://example.com/jobs/1003", source="greenhouse", external_id="1003", location="London", status="saved", match_reason="title keyword: graduate")
    response = client.post(f"/api/discovery/opportunities/{opp_id}/convert")
    assert response.status_code == 200
    data = response.json()
    assert data["company"] == "TestCorp3"
    assert data["role"] == "Graduate Software Engineer"
    assert data["status"] == "converted"
    assert "job_id" in data
    jobs_resp = client.get("/api/jobs")
    assert any(j["company"] == "TestCorp3" for j in jobs_resp.json())


def test_convert_already_converted():
    opp_id = _make_opp(company="TestCorp4", title="Graduate Software Engineer", url="https://example.com/jobs/1004", source="greenhouse", external_id="1004", location="London", status="converted", match_reason="title keyword: graduate")
    response = client.post(f"/api/discovery/opportunities/{opp_id}/convert")
    assert response.status_code == 409


def test_list_opportunities_with_status_filter():
    from tests.conftest import TestingSessionLocal
    db = TestingSessionLocal()
    try:
        from app.models.opportunity import Opportunity
        for i, status in enumerate(["new", "saved", "new"]):
            db.add(Opportunity(company=f"Co{i}", title="Software Engineer", url="https://example.com", source="greenhouse", external_id=f"ext-{i}", status=status, match_reason="title keyword: software"))
        db.commit()
    finally:
        db.close()
    response = client.get("/api/discovery/opportunities?status=new")
    assert response.status_code == 200
    assert len(response.json()) == 2
