import asyncio
import json
import uuid
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
from postgrest.exceptions import APIError
from pydantic import SecretStr

from app.assistant.outputs import Citation
from app.auth.dependencies import CurrentUser
from app.config import settings
from app.database import chats, supabase
from app.database.users import ensure_user
from app.schemas.chat import ThreadResponse

USER_ID = uuid.uuid4()
THREAD_ID = uuid.uuid4()
ANSWER_ID = uuid.uuid4()
NOW = "2026-12-20T10:00:00+00:00"


class FakeSupabase:
    """Fake PostgREST server: records requests, answers each (method, table) with canned rows."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.rows: dict[tuple[str, str], list[dict]] = {}
        self.status = 200

    def respond(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"message": "refused"})
        if "/rpc/" in request.url.path:  # a function returning void sends no body
            return httpx.Response(204)
        table = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json=self.rows.get((request.method, table), []))

    def sent(self, method: str, table: str) -> list[httpx.Request]:
        return [
            r
            for r in self.requests
            if r.method == method and r.url.path.endswith(f"/{table}")
        ]


@pytest.fixture
def server(monkeypatch) -> FakeSupabase:
    fake = FakeSupabase()
    monkeypatch.setattr(settings, "supabase_url", "https://test.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "anon-key")
    monkeypatch.setattr(settings, "supabase_service_role_key", SecretStr("service-key"))
    monkeypatch.setattr(
        supabase,
        "_http_client",
        httpx.AsyncClient(transport=httpx.MockTransport(fake.respond)),
    )
    monkeypatch.setattr(supabase, "_service_role_client", None)
    return fake


def run(query):
    """Run one data-layer call against a fresh per-user client."""

    async def go():
        return await query(await supabase.create_user_client("sara-token"))

    return asyncio.run(go())


def thread(title: str) -> ThreadResponse:
    return ThreadResponse(id=THREAD_ID, title=title, created_at=NOW, updated_at=NOW)


def append(client, title: str, citations: list[dict] | None = None):
    return chats.append_turn(
        client,
        thread=thread(title),
        question="What is revenue?",
        assistant_message_id=ANSWER_ID,
        reply="Placeholder.",
        citations=citations or [],
    )


def test_append_turn_saves_everything_in_one_call_as_the_user(server):
    citation = {"chunk_id": str(uuid.uuid4()), "citation_index": 1}

    run(lambda client: append(client, "New chat", [citation]))

    [call] = server.requests
    assert call.url.path.endswith("/rpc/append_chat_turn")
    assert call.headers["authorization"] == "Bearer sara-token"
    assert json.loads(call.content) == {
        "p_thread_id": str(THREAD_ID),
        "p_question": "What is revenue?",
        "p_answer_id": str(ANSWER_ID),
        "p_answer": "Placeholder.",
        "p_citations": [citation],
        "p_new_title": "What is revenue?",
    }


def test_custom_title_is_kept(server):
    run(lambda client: append(client, "My research"))

    assert json.loads(server.requests[0].content)["p_new_title"] is None


def test_a_failed_save_raises(server):
    server.status = 400

    with pytest.raises(APIError):
        run(lambda client: append(client, "New chat"))


def test_citation_row_copies_the_filing_details():
    passage = SimpleNamespace(
        chunk_id=uuid.uuid4(),
        ticker="AAPL",
        company_name="Apple Inc.",
        form="10-K",
        filing_date=date(2024, 11, 1),
        page="23",
        section="Item 7. MD&A",
    )
    citation = Citation(
        index=2, chunk_id=passage.chunk_id, quote="Services net sales rose"
    )

    row = chats.citation_row(citation, passage)

    assert row == {
        "chunk_id": str(passage.chunk_id),
        "citation_index": 2,
        "excerpt": "Services net sales rose",
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "form": "10-K",
        "filing_date": "2024-11-01",
        "page": "23",
        "section": "Item 7. MD&A",
    }


def test_get_thread_returns_none_when_rls_hides_it(server):
    assert run(lambda client: chats.get_thread(client, THREAD_ID, USER_ID)) is None


def test_get_thread_filters_by_id_and_owner(server):
    server.rows[("GET", "chat_threads")] = [
        {"id": str(THREAD_ID), "title": "T", "created_at": NOW, "updated_at": NOW}
    ]

    found = run(lambda client: chats.get_thread(client, THREAD_ID, USER_ID))

    assert found.title == "T"
    params = server.sent("GET", "chat_threads")[0].url.params
    assert params["id"] == f"eq.{THREAD_ID}"
    assert params["user_id"] == f"eq.{USER_ID}"


def test_delete_reports_whether_a_row_was_deleted(server):
    assert run(lambda client: chats.delete_thread(client, THREAD_ID, USER_ID)) is False

    server.rows[("DELETE", "chat_threads")] = [{"id": str(THREAD_ID)}]
    assert run(lambda client: chats.delete_thread(client, THREAD_ID, USER_ID)) is True


def test_list_threads_is_newest_first_and_limited(server):
    run(lambda client: chats.list_threads(client, USER_ID, 7))

    params = server.sent("GET", "chat_threads")[0].url.params
    assert params["select"] == chats.THREAD_COLUMNS
    assert params["order"] == "updated_at.desc"
    assert params["limit"] == "7"
    assert params["user_id"] == f"eq.{USER_ID}"


def test_load_messages_orders_by_sequence(server):
    server.rows[("GET", "chat_messages")] = [
        {
            "id": "a",
            "role": "user",
            "content": "q",
            "parts": [{"type": "text", "text": "q"}],
        }
    ]

    messages = run(lambda client: chats.load_messages(client, THREAD_ID))

    assert [m.parts[0].text for m in messages] == ["q"]
    assert server.sent("GET", "chat_messages")[0].url.params["order"] == "sequence.asc"


def test_load_messages_fetches_citations_in_the_same_request(server):
    run(lambda client: chats.load_messages(client, THREAD_ID))

    assert len(server.requests) == 1
    select = server.requests[0].url.params["select"]
    assert "citations:message_citations(" in select
    assert "source_documents(fiscal_year)" in select


def test_ensure_user_upserts_with_the_service_role_key(server):
    asyncio.run(ensure_user(CurrentUser(id=USER_ID, email="sara@example.com")))

    [upsert] = server.sent("POST", "users")
    assert upsert.headers["authorization"] == "Bearer service-key"
    assert "resolution=merge-duplicates" in upsert.headers["prefer"]
    assert json.loads(upsert.content) == {
        "id": str(USER_ID),
        "email": "sara@example.com",
    }
