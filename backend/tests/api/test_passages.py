import uuid

import pytest
from fastapi.testclient import TestClient

from app.api import passages as passages_api
from app.api.dependencies import get_user_client
from app.main import app
from app.schemas.passages import PassageResponse

CHUNK_ID = uuid.uuid4()
USER_CLIENT = object()


@pytest.fixture
def client():
    app.dependency_overrides[get_user_client] = lambda: USER_CLIENT
    yield TestClient(app)
    app.dependency_overrides.clear()


def answer_with(monkeypatch, passage: PassageResponse | None) -> None:
    async def get_passage(client, chunk_id):
        assert client is USER_CLIENT and chunk_id == CHUNK_ID
        return passage

    monkeypatch.setattr(passages_api, "get_passage", get_passage)


def test_passage_needs_a_login():
    assert TestClient(app).get(f"/passages/{CHUNK_ID}").status_code == 401


def test_passage_is_returned_with_its_filing_link(client, monkeypatch):
    url = "https://www.sec.gov/aapl.htm"
    answer_with(
        monkeypatch, PassageResponse(id=CHUNK_ID, text="Net sales", source_url=url)
    )

    response = client.get(f"/passages/{CHUNK_ID}")

    assert response.status_code == 200
    assert response.json() == {
        "id": str(CHUNK_ID),
        "text": "Net sales",
        "sourceUrl": url,
    }


def test_unknown_passage_is_404(client, monkeypatch):
    answer_with(monkeypatch, None)

    response = client.get(f"/passages/{CHUNK_ID}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Passage not found"}


def test_passage_id_must_be_a_uuid(client):
    assert client.get("/passages/not-a-uuid").status_code == 422
