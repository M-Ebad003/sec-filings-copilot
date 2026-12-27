import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth.dependencies import CurrentUser, get_current_user
from app.config import settings
from app.main import app

SARA = CurrentUser(id=uuid.uuid4(), email="sara@example.com")


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health_needs_no_login(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_me_returns_the_signed_in_user(client):
    app.dependency_overrides[get_current_user] = lambda: SARA

    response = client.get("/me")

    assert response.status_code == 200
    assert response.json() == {"id": str(SARA.id), "email": "sara@example.com"}


def test_me_without_token_is_401(client):
    assert client.get("/me").status_code == 401


def test_browser_app_is_allowed_by_cors(client):
    origin = settings.cors_origins[0]
    response = client.options(
        "/me",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )

    assert response.headers["access-control-allow-origin"] == origin
