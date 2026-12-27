import asyncio
import uuid

import httpx
import pytest

from app.config import settings
from app.database import supabase
from app.database.passages import get_passage

CHUNK_ID = uuid.uuid4()


@pytest.fixture
def fetch(monkeypatch):
    """Call get_passage against a fake PostgREST that answers with `rows`."""
    monkeypatch.setattr(settings, "supabase_url", "https://test.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "anon-key")
    requests: list[httpx.Request] = []

    def call(rows: list[dict]):
        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json=rows)

        http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        monkeypatch.setattr(supabase, "_http_client", http)

        async def go():
            client = await supabase.create_user_client("sara-token")
            return await get_passage(client, CHUNK_ID)

        return asyncio.run(go()), requests

    return call


def test_passage_text_and_filing_link_load_in_one_request_as_the_user(fetch):
    url = "https://www.sec.gov/aapl.htm"
    passage, requests = fetch(
        [{"id": str(CHUNK_ID), "text": "Net sales", "document": {"source_url": url}}]
    )

    assert (passage.id, passage.text, passage.source_url) == (
        CHUNK_ID,
        "Net sales",
        url,
    )
    [request] = requests
    assert request.url.params["id"] == f"eq.{CHUNK_ID}"
    assert request.headers["authorization"] == "Bearer sara-token"


def test_missing_passage_is_none(fetch):
    assert fetch([])[0] is None
