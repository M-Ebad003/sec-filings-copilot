import uuid

import pytest
from fastapi.testclient import TestClient

from app.api import chat as chat_api
from app.api import dependencies
from app.auth.dependencies import CurrentUser, get_access_token, get_current_user
from app.main import app
from app.schemas.chat import ThreadResponse

SARA = CurrentUser(id=uuid.uuid4(), email="sara@example.com")
THREAD_ID = uuid.uuid4()
NOW = "2026-12-20T10:00:00Z"
USER_CLIENT = object()


def make_thread(title: str = "New chat") -> ThreadResponse:
    return ThreadResponse(id=THREAD_ID, title=title, created_at=NOW, updated_at=NOW)


class FakeData:
    """Stands in for the data layer; `log` records calls in the order they happen."""

    def __init__(self) -> None:
        self.thread: ThreadResponse | None = make_thread()
        self.log: list[tuple] = []

    async def get_thread(self, client, thread_id, user_id):
        assert client is USER_CLIENT and user_id == SARA.id
        self.log.append(("get_thread", thread_id))
        return self.thread

    async def answer_turn(self, **kwargs):
        self.log.append(("answer_turn", kwargs))
        yield "data: turn\n\n"

    async def delete_thread(self, client, thread_id, user_id):
        return self.thread is not None

    async def load_messages(self, client, thread_id):
        return [{"id": "m1", "role": "user", "parts": [{"type": "text", "text": "hi"}]}]

    async def list_threads(self, client, user_id, limit):
        self.log.append(("list_threads", limit))
        return [self.thread]

    async def ensure_user(self, user):
        self.log.append(("ensure_user", user.id))

    async def create_thread(self, client, user_id, title):
        self.log.append(("create_thread", title))
        return make_thread(title or "New chat")


@pytest.fixture
def data(monkeypatch) -> FakeData:
    fake = FakeData()
    for name in (
        "get_thread",
        "answer_turn",
        "delete_thread",
        "load_messages",
        "list_threads",
        "ensure_user",
        "create_thread",
    ):
        monkeypatch.setattr(chat_api, name, getattr(fake, name))

    async def create_user_client(token):
        assert token == "sara-token"
        return USER_CLIENT

    monkeypatch.setattr(dependencies, "create_user_client", create_user_client)
    return fake


@pytest.fixture
def client(data):
    app.dependency_overrides[get_current_user] = lambda: SARA
    app.dependency_overrides[get_access_token] = lambda: "sara-token"
    yield TestClient(app)
    app.dependency_overrides.clear()


def user_message(text: str, *extra_parts: dict) -> dict:
    return {
        "id": "abc",
        "role": "user",
        "parts": [{"type": "text", "text": text}, *extra_parts],
    }


def stream(client, *messages: dict):
    return client.post(
        "/chat/stream", json={"threadId": str(THREAD_ID), "messages": list(messages)}
    )


def test_chat_routes_need_a_login():
    assert TestClient(app).get("/chat/threads").status_code == 401


def test_stream_sends_ai_sdk_headers_and_the_turns_events(client, data):
    response = stream(client, user_message("What is revenue?"))

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/event-stream"
    assert response.headers["x-vercel-ai-ui-message-stream"] == "v1"
    assert response.headers["cache-control"] == "no-cache"
    assert response.text == "data: turn\n\n"


def test_stream_passes_the_question_and_earlier_turns(client, data):
    stream(
        client,
        user_message("What was Apple's revenue?"),
        {
            "id": "a",
            "role": "assistant",
            "parts": [{"type": "text", "text": "$391B [1]"}],
        },
        user_message("And in 2023?"),
    )

    [(_, turn)] = [entry for entry in data.log if entry[0] == "answer_turn"]
    assert turn["client"] is USER_CLIENT
    assert turn["thread"].id == THREAD_ID
    assert turn["question"] == "And in 2023?"
    assert turn["earlier"] == [
        ("user", "What was Apple's revenue?"),
        ("assistant", "$391B [1]"),
    ]


def test_stream_ignores_unknown_part_types(client, data):
    response = stream(
        client,
        {"id": "s", "role": "assistant", "parts": [{"type": "step-start"}]},
        user_message("hi", {"type": "step-start"}, {"type": "file", "url": "x"}),
    )

    assert response.status_code == 200


def test_stream_404s_for_a_thread_that_is_not_the_callers(client, data):
    data.thread = None

    response = stream(client, user_message("hi"))

    assert response.status_code == 404
    assert response.json() == {"detail": "Thread not found"}
    assert not [entry for entry in data.log if entry[0] == "answer_turn"]


@pytest.mark.parametrize(
    "messages",
    [
        [],
        [{"id": "a", "role": "assistant", "parts": [{"type": "text", "text": "x"}]}],
        [user_message("   ")],
        [user_message("x" * 4001)],
    ],
    ids=["no-messages", "no-user-message", "empty", "too-long"],
)
def test_stream_422s_for_unusable_messages(client, data, messages):
    response = stream(client, *messages)

    assert response.status_code == 422
    assert data.log == []


def test_create_thread_makes_the_user_row_first_and_returns_201(client, data):
    response = client.post("/chat/threads", json={})

    assert response.status_code == 201
    assert response.json() == {
        "id": str(THREAD_ID),
        "title": "New chat",
        "createdAt": "2026-12-20T10:00:00Z",
        "updatedAt": "2026-12-20T10:00:00Z",
    }
    assert data.log == [("ensure_user", SARA.id), ("create_thread", None)]


def test_create_thread_trims_the_title(client, data):
    response = client.post("/chat/threads", json={"title": "  Apple  "})

    assert response.json()["title"] == "Apple"


def test_list_threads_defaults_to_50(client, data):
    response = client.get("/chat/threads")

    assert response.status_code == 200
    assert response.json()["threads"][0]["updatedAt"] == "2026-12-20T10:00:00Z"
    assert data.log == [("list_threads", 50)]


@pytest.mark.parametrize("limit", [0, 101])
def test_list_threads_rejects_a_bad_limit(client, limit):
    assert client.get(f"/chat/threads?limit={limit}").status_code == 422


def test_messages_are_returned_for_the_callers_thread(client, data):
    response = client.get(f"/chat/threads/{THREAD_ID}/messages")

    assert response.status_code == 200
    assert response.json() == {
        "messages": [
            {"id": "m1", "role": "user", "parts": [{"type": "text", "text": "hi"}]}
        ]
    }


def test_messages_404_for_a_thread_that_is_not_the_callers(client, data):
    data.thread = None

    assert client.get(f"/chat/threads/{THREAD_ID}/messages").status_code == 404


def test_delete_returns_204_then_404_when_not_found(client, data):
    response = client.delete(f"/chat/threads/{THREAD_ID}")
    assert response.status_code == 204
    assert response.content == b""

    data.thread = None
    assert client.delete(f"/chat/threads/{THREAD_ID}").status_code == 404
