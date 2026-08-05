from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import app.db as db
import app.services as services
from app.main import app


@pytest.fixture
def raw_client(tmp_path, monkeypatch):
    """Run every test against a fresh SQLite database."""
    test_settings = SimpleNamespace(
        database_path=tmp_path / "orbit-test.db",
        monthly_ai_budget_usd=25.0,
    )
    monkeypatch.setattr(db, "settings", test_settings)
    monkeypatch.setattr(services, "settings", test_settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(raw_client):
    """Authenticated client used by the business and AI endpoint tests."""
    response = raw_client.post(
        "/api/auth/login",
        json={"email": "admin@orbit.local", "password": "orbit-demo"},
    )
    assert response.status_code == 200
    yield raw_client
