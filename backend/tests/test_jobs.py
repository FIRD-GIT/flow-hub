"""
Job API tests
"""

def test_create_and_get_job():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)

    # Create job
    response = client.post("/api/jobs", json={
        "company": "Google",
        "role": "Software Engineer",
        "date_applied": "2026-01-01T00:00:00",
        "source": "manual",
    })
    assert response.status_code == 200
    job_id = response.json()["id"]

    # Get job
    response = client.get(f"/api/jobs/{job_id}")
    assert response.status_code == 200
    assert response.json()["company"] == "Google"


def test_update_job():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)

    # Create job
    response = client.post("/api/jobs", json={
        "company": "Meta",
        "role": "Data Scientist",
        "date_applied": "2026-01-01T00:00:00",
        "source": "manual",
    })
    job_id = response.json()["id"]

    # Update job
    response = client.patch(f"/api/jobs/{job_id}", json={"status": "applied"})
    assert response.status_code == 200
    assert response.json()["status"] == "applied"


def test_delete_job():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)

    # Create job
    response = client.post("/api/jobs", json={
        "company": "Amazon",
        "role": "SDE",
        "date_applied": "2026-01-01T00:00:00",
        "source": "manual",
    })
    job_id = response.json()["id"]

    # Delete job
    response = client.delete(f"/api/jobs/{job_id}")
    assert response.status_code == 200

    # Verify deleted
    response = client.get(f"/api/jobs/{job_id}")
    assert response.status_code == 404


def test_invalid_status_is_rejected():
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).post("/api/jobs", json={
        "company": "Example",
        "role": "Engineer",
        "source": "manual",
        "status": "not-a-status",
    })
    assert response.status_code == 422


def test_job_summary_counts():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    for company, status in [("A", "saved"), ("B", "applied"), ("C", "interview"), ("D", "offer"), ("E", "rejected")]:
        response = client.post("/api/jobs", json={
            "company": company,
            "role": "Engineer",
            "source": "manual",
            "status": status,
        })
        assert response.status_code == 200

    data = client.get("/api/jobs/summary").json()
    assert data["total"] == 5
    assert data["active"] == 3
    assert data["counts_by_status"]["saved"] == 1
    assert data["counts_by_status"]["interview"] == 1
    assert data["counts_by_status"]["rejected"] == 1
    assert data["applied_this_week"] == 0
    assert data["interviews"] == 1
    assert data["offers"] == 1
    assert data["overdue_actions"] == 0
    assert data["deadlines_within_7_days"] == 0


def test_job_activity_records_create_status_notes_and_dates_and_is_scoped():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    created = client.post("/api/jobs", json={
        "company": "Activity Co",
        "role": "Engineer",
        "source": "manual",
        "status": "saved",
    })
    assert created.status_code == 200
    job_id = created.json()["id"]
    other = client.post("/api/jobs", json={
        "company": "Other Co", "role": "Analyst", "source": "manual"
    })
    assert other.status_code == 200

    updated = client.patch(f"/api/jobs/{job_id}", json={
        "status": "interview",
        "notes": "Prepare examples",
        "deadline": "2026-12-01T00:00:00",
        "next_action_at": "2026-11-01T00:00:00",
    })
    assert updated.status_code == 200
    activity = client.get(f"/api/jobs/{job_id}/activity?limit=10")
    assert activity.status_code == 200
    entries = activity.json()
    assert entries[0]["action"] in {"next_action_at_changed", "deadline_changed", "notes_changed", "status_changed"}
    details = " ".join(entry["details"] for entry in entries)
    assert "Status changed from Saved to Interview." in details
    assert "Application notes changed." in details
    assert len(entries) == 5

    other_entries = client.get(f"/api/jobs/{other.json()['id']}/activity").json()
    assert len(other_entries) == 1
    assert other_entries[0]["action"] == "created"


def test_job_activity_missing_job_returns_404():
    from fastapi.testclient import TestClient
    from app.main import app

    assert TestClient(app).get("/api/jobs/999999/activity").status_code == 404


def test_follow_up_queue_priority_deduplication_and_exclusions():
    from datetime import timedelta
    from fastapi.testclient import TestClient

    from app.utils.clock import naive_utcnow
    from app.main import app

    client = TestClient(app)
    now = naive_utcnow()
    cases = [
        ("Overdue", "applied", now - timedelta(days=10), now - timedelta(days=1), now + timedelta(days=2)),
        ("Soon", "assessment", now - timedelta(days=2), now + timedelta(days=2), None),
        ("Deadline", "saved", None, None, now + timedelta(days=3)),
        ("Stale", "interview", now - timedelta(days=8), None, None),
        ("Rejected", "rejected", now - timedelta(days=20), now - timedelta(days=1), now + timedelta(days=1)),
        ("Withdrawn", "withdrawn", now - timedelta(days=20), now - timedelta(days=1), now + timedelta(days=1)),
    ]
    for company, status, applied, action, deadline in cases:
        response = client.post("/api/jobs", json={
            "company": company, "role": "Engineer", "source": "manual", "status": status,
            "date_applied": applied.isoformat() if applied else None,
            "next_action_at": action.isoformat() if action else None,
            "deadline": deadline.isoformat() if deadline else None,
        })
        assert response.status_code == 200

    data = client.get("/api/jobs/follow-ups").json()
    assert data["total_count"] == 4
    assert [item["company"] for item in data["items"]] == ["Overdue", "Soon", "Deadline", "Stale"]
    assert data["items"][0]["attention_type"] == "overdue_follow_up"
    assert data["items"][1]["attention_type"] == "upcoming_follow_up"
    assert data["items"][2]["attention_type"] == "upcoming_deadline"
    assert data["items"][3]["attention_type"] == "stale_application"


def test_follow_up_queue_empty():
    from fastapi.testclient import TestClient
    from app.main import app

    data = TestClient(app).get("/api/jobs/follow-ups").json()
    assert data == {"total_count": 0, "items": []}
