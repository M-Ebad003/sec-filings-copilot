import uuid
from types import SimpleNamespace
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError, AuthRetryableError

from app.auth import dependencies
from app.auth.dependencies import CurrentUser, get_current_user

SARA_ID = uuid.uuid4()

app = FastAPI()


@app.get("/me")
async def me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict[str, str]:
    return {"id": str(user.id), "email": user.email}


def fake_supabase(monkeypatch, get_user) -> list[str]:
    """Replace the Supabase login check; returns the tokens it was asked about."""
    seen: list[str] = []

    async def record(jwt: str):
        seen.append(jwt)
        return await get_user(jwt)

    async def get_anon_client():
        return SimpleNamespace(auth=SimpleNamespace(get_user=record))

    monkeypatch.setattr(dependencies, "get_anon_client", get_anon_client)
    return seen


def call(headers: dict[str, str] | None = None):
    return TestClient(app).get("/me", headers=headers or {})


async def sara(_jwt: str):
    return SimpleNamespace(
        user=SimpleNamespace(id=str(SARA_ID), email="sara@example.com")
    )


def test_valid_token_gives_the_user(monkeypatch):
    seen = fake_supabase(monkeypatch, sara)

    response = call({"Authorization": "Bearer good-token"})

    assert response.status_code == 200
    assert response.json() == {"id": str(SARA_ID), "email": "sara@example.com"}
    assert seen == ["good-token"]


@pytest.mark.parametrize(
    "headers",
    [
        None,
        {"Authorization": "good-token"},
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer  "},
    ],
    ids=["no header", "no scheme", "wrong scheme", "empty token"],
)
def test_missing_token_is_rejected_before_calling_supabase(monkeypatch, headers):
    seen = fake_supabase(monkeypatch, sara)

    response = call(headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert seen == []


def test_invalid_token_is_401(monkeypatch):
    async def reject(_jwt: str):
        raise AuthApiError("invalid JWT", 401, "bad_jwt")

    fake_supabase(monkeypatch, reject)

    response = call({"Authorization": "Bearer expired"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired token"}


def test_supabase_down_is_502_not_a_login_failure(monkeypatch):
    async def down(_jwt: str):
        raise AuthRetryableError("connection refused", 0)

    fake_supabase(monkeypatch, down)

    response = call({"Authorization": "Bearer good-token"})

    assert response.status_code == 502
