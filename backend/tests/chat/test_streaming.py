import asyncio
import json
import uuid

from app.chat import streaming


def parse(chunk: str) -> dict:
    assert chunk.startswith("data: ") and chunk.endswith("\n\n")
    return json.loads(chunk.removeprefix("data: "))


def test_text_streams_word_deltas_that_rebuild_the_exact_text(monkeypatch):
    monkeypatch.setattr(streaming, "STREAM_WORD_DELAY_SECONDS", 0)
    content = 'Hello  there,\nworld "x" [1]'

    async def collect() -> list[str]:
        return [chunk async for chunk in streaming.text(content)]

    events = [parse(chunk) for chunk in asyncio.run(collect())]

    assert events[0]["type"] == "text-start" and events[-1]["type"] == "text-end"
    assert all(event["id"] == events[0]["id"] for event in events)
    assert "".join(event["delta"] for event in events[1:-1]) == content


def test_status_is_a_transient_data_part():
    assert parse(streaming.status("Searching")) == {
        "type": "data-status",
        "data": {"message": "Searching"},
        "transient": True,
    }


def test_simple_events_match_the_ai_sdk_protocol():
    message_id = uuid.uuid4()

    assert parse(streaming.start(message_id)) == {
        "type": "start",
        "messageId": str(message_id),
    }
    assert parse(streaming.citations([{"index": 1}])) == {
        "type": "data-citations",
        "data": {"citations": [{"index": 1}]},
    }
    assert parse(streaming.error("Busy")) == {"type": "error", "errorText": "Busy"}
    assert parse(streaming.finish()) == {"type": "finish"}
    assert streaming.done() == "data: [DONE]\n\n"
