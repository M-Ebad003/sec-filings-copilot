import asyncio

import httpx
import pytest
from pydantic import SecretStr

from app.config import settings
from app.database import supabase


@pytest.fixture
def sent(monkeypatch) -> list[httpx.Request]:
    """Fake keys and a fake Supabase server that records every request."""
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=[])

    monkeypatch.setattr(settings, "supabase_url", "https://test.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "anon-key")
    monkeypatch.setattr(settings, "supabase_service_role_key", SecretStr("service-key"))
    monkeypatch.setattr(
        supabase,
        "_http_client",
        httpx.AsyncClient(transport=httpx.MockTransport(respond)),
    )
    monkeypatch.setattr(supabase, "_service_role_client", None)
    return requests


async def select_threads(client) -> None:
    await client.table("chat_threads").select("id").execute()


def test_user_client_acts_as_the_user(sent):
    async def run():
        await select_threads(await supabase.create_user_client("sara-token"))

    asyncio.run(run())

    assert sent[0].headers["apikey"] == "anon-key"
    assert sent[0].headers["authorization"] == "Bearer sara-token"


def test_users_sharing_connections_never_get_each_others_token(sent):
    async def run():
        sara = await supabase.create_user_client("sara-token")
        omar = await supabase.create_user_client("omar-token")
        await asyncio.gather(
            select_threads(sara), select_threads(omar), select_threads(sara)
        )

    asyncio.run(run())

    tokens = sorted(request.headers["authorization"] for request in sent)
    assert tokens == ["Bearer omar-token", "Bearer sara-token", "Bearer sara-token"]


def test_service_role_client_uses_service_key_and_is_reused(sent):
    async def run():
        first = await supabase.get_service_role_client()
        assert await supabase.get_service_role_client() is first
        await select_threads(first)

    asyncio.run(run())

    assert sent[0].headers["apikey"] == "service-key"
    assert sent[0].headers["authorization"] == "Bearer service-key"
