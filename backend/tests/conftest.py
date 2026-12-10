"""
Backend tests
Run with: pytest
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import Base, get_db

# Test database
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})


# Enforce foreign keys on SQLite so tests exercise the same referential
# behaviour as PostgreSQL (cascades, FK violations), not a lax subset.
@event.listens_for(engine, "connect")
def _enable_sqlite_fk(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db_session():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["message"] == "FLOW Hub API"


def test_api_root():
    response = client.get("/api")
    assert response.status_code == 200
    assert "endpoints" in response.json()


def test_create_job():
    response = client.post("/api/jobs", json={
        "company": "Test Corp",
        "role": "Software Engineer",
        "date_applied": "2026-01-01T00:00:00",
        "source": "manual",
    })
    assert response.status_code == 200
    data = response.json()
    assert data["company"] == "Test Corp"
    assert data["role"] == "Software Engineer"


def test_list_jobs():
    response = client.get("/api/jobs")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_get_nonexistent_job():
    response = client.get("/api/jobs/999")
    assert response.status_code == 404
