"""The AI SDK v5 UI message stream (Server-Sent Events): one function per event type."""

import asyncio
import json
import re
import uuid
from collections.abc import AsyncIterator
from typing import Any

# The answer is complete (and checked) before it streams, so this pace is only for feel.
STREAM_WORD_DELAY_SECONDS = 0.015

STREAM_HEADERS = {
    "Content-Type": "text/event-stream",
    "x-vercel-ai-ui-message-stream": "v1",
    "Cache-Control": "no-cache",
}

# A word plus the whitespace after it, so the deltas join back into the exact text.
_WORD = re.compile(r"\S+\s*")


def _event(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, separators=(',', ':'))}\n\n"


def start(message_id: uuid.UUID) -> str:
    return _event({"type": "start", "messageId": str(message_id)})


def status(message: str) -> str:
    # Transient: shown while waiting, never stored in the message.
    return _event(
        {"type": "data-status", "data": {"message": message}, "transient": True}
    )


async def text(content: str) -> AsyncIterator[str]:
    text_id = str(uuid.uuid4())
    yield _event({"type": "text-start", "id": text_id})
    for word in _WORD.findall(content):
        await asyncio.sleep(STREAM_WORD_DELAY_SECONDS)
        yield _event({"type": "text-delta", "id": text_id, "delta": word})
    yield _event({"type": "text-end", "id": text_id})


def citations(items: list[dict[str, Any]]) -> str:
    return _event({"type": "data-citations", "data": {"citations": items}})


def error(message: str) -> str:
    return _event({"type": "error", "errorText": message})


def finish() -> str:
    return _event({"type": "finish"})


def done() -> str:
    return "data: [DONE]\n\n"
