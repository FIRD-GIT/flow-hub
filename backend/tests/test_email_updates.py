"""Email Updates Inbox tests. All external services are mocked."""
import pytest
from unittest.mock import AsyncMock, patch

from tests.conftest import client, TestingSessionLocal


def _make_job(**kw):
    db = TestingSessionLocal()
    try:
        from app.models.job import Job
        job = Job(**kw)
        db.add(job)
        db.commit()
        db.refresh(job)
        return job.id
    finally:
        db.close()


def _make_update(**kw):
    db = TestingSessionLocal()
    try:
        from app.models.email_update import EmailUpdate
        record = EmailUpdate(**kw)
        db.add(record)
        db.commit()
        db.refresh(record)
        return record.id
    finally:
        db.close()


# ── List / Get ──────────────────────────────────────────────────────────────

def test_list_updates_empty():
    response = client.get("/api/email-updates/updates")
    assert response.status_code == 200
    assert response.json() == []


def test_get_update_not_found():
    response = client.get("/api/email-updates/updates/999")
    assert response.status_code == 404


def test_list_updates_filter_by_review_status():
    _make_update(
        job_id=_make_job(company="FilterCo", role="Engineer", source="manual", status="new"),
        message_id="filter-1",
        detected_category="interview",
        proposed_status="interview",
        confidence="0.95",
        rationale="test",
        review_status="pending",
    )
    _make_update(
        job_id=_make_job(company="FilterCo2", role="Engineer", source="manual", status="new"),
        message_id="filter-2",
        detected_category="offer",
        proposed_status="offer",
        confidence="0.90",
        rationale="test",
        review_status="approved",
    )
    response = client.get("/api/email-updates/updates?review_status=pending")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["review_status"] == "pending"


# ── Review ──────────────────────────────────────────────────────────────────

def test_approve_update_changes_job_status():
    job_id = _make_job(company="TestCo", role="Engineer", source="manual", status="applied")
    update_id = _make_update(
        job_id=job_id,
        message_id="approve-1",
        detected_category="offer",
        proposed_status="offer",
        confidence="0.92",
        rationale="test",
        review_status="pending",
    )
    response = client.post(
        f"/api/email-updates/updates/{update_id}/review",
        json={"review_status": "approved"},
    )
    assert response.status_code == 200
    assert response.json()["review_status"] == "approved"

    import sqlalchemy.orm
    db = TestingSessionLocal()
    try:
        from app.models.job import Job
        job = db.get(Job, job_id)
        assert job.status == "offer"
    finally:
        db.close()


def test_dismiss_update_leaves_job_status():
    job_id = _make_job(company="TestCo2", role="Engineer", source="manual", status="applied")
    update_id = _make_update(
        job_id=job_id,
        message_id="dismiss-1",
        detected_category="rejection",
        proposed_status="rejected",
        confidence="0.85",
        rationale="test",
        review_status="pending",
    )
    response = client.post(
        f"/api/email-updates/updates/{update_id}/review",
        json={"review_status": "dismissed"},
    )
    assert response.status_code == 200
    assert response.json()["review_status"] == "dismissed"

    db = TestingSessionLocal()
    try:
        from app.models.job import Job
        job = db.get(Job, job_id)
        assert job.status == "applied"
    finally:
        db.close()


def test_approve_already_reviewed_returns_409():
    job_id = _make_job(company="TestCo3", role="Engineer", source="manual", status="applied")
    update_id = _make_update(
        job_id=job_id,
        message_id="already-1",
        detected_category="offer",
        proposed_status="offer",
        confidence="0.90",
        rationale="test",
        review_status="approved",
    )
    response = client.post(
        f"/api/email-updates/updates/{update_id}/review",
        json={"review_status": "approved"},
    )
    assert response.status_code == 409


def test_review_invalid_status():
    update_id = _make_update(
        message_id="invalid-status-1",
        detected_category="other",
        review_status="pending",
    )
    response = client.post(
        f"/api/email-updates/updates/{update_id}/review",
        json={"review_status": "bogus"},
    )
    assert response.status_code == 422


# ── Sync ────────────────────────────────────────────────────────────────────

def test_sync_without_gmail_configured():
    """When Gmail is not configured, sync returns a friendly message."""
    result = client.post("/api/email-updates/sync").json()
    assert result["checked"] == 0
    assert result["suggestions_created"] == 0
    assert "not configured" in result["message"].lower()


# ── Setup status ────────────────────────────────────────────────────────────

def test_gmail_setup_status():
    response = client.get("/api/email-updates/setup")
    assert response.status_code == 200
    data = response.json()
    assert "configured" in data
    assert "client_id_present" in data
    assert "client_secret_present" in data
    assert "refresh_token_present" in data
