import uuid

import pytest
from fastapi import HTTPException

from app.chat.messages import (
    DEFAULT_THREAD_TITLE,
    MAX_MESSAGE_LENGTH,
    last_user_text,
    row_to_history_message,
    title_from_text,
)
from app.schemas.chat import MAX_TITLE_LENGTH, UIMessage


def message(role: str, *texts: str, extra_parts: list[dict] | None = None) -> UIMessage:
    parts = [{"type": "text", "text": text} for text in texts] + (extra_parts or [])
    return UIMessage.model_validate({"id": "m1", "role": role, "parts": parts})


def test_unknown_part_types_are_accepted_and_dropped():
    parsed = message(
        "assistant",
        "hello",
        extra_parts=[{"type": "step-start"}, {"type": "reasoning", "text": "hmm"}],
    )

    assert [part.text for part in parsed.parts] == ["hello"]


def test_last_user_text_uses_the_newest_user_message_trimmed():
    messages = [
        message("user", "first"),
        message("assistant", "reply"),
        message("user", "  second ", "part  "),
    ]

    assert last_user_text(messages) == "second part"


@pytest.mark.parametrize(
    "messages",
    [
        [],
        [message("assistant", "only me")],
        [message("user", "   ")],
        [message("user", extra_parts=[{"type": "step-start"}])],
        [message("user", "x" * (MAX_MESSAGE_LENGTH + 1))],
    ],
    ids=["no-messages", "no-user-message", "blank", "no-text-parts", "too-long"],
)
def test_last_user_text_rejects_unusable_messages(messages):
    with pytest.raises(HTTPException) as error:
        last_user_text(messages)

    assert error.value.status_code == 422


def test_last_user_text_allows_exactly_the_limit():
    text = "x" * MAX_MESSAGE_LENGTH

    assert last_user_text([message("user", text)]) == text


def test_a_saved_row_becomes_a_history_message():
    message_id = uuid.uuid4()
    parts = [{"type": "text", "text": "Hi there"}]

    restored = row_to_history_message(
        {"id": str(message_id), "role": "assistant", "content": "Hi", "parts": parts}
    )

    assert restored.model_dump() == {
        "id": str(message_id),
        "role": "assistant",
        "parts": parts,
    }


def test_row_without_parts_falls_back_to_content():
    restored = row_to_history_message(
        {"id": uuid.uuid4(), "role": "user", "content": "old row", "parts": None}
    )

    assert restored.parts[0].text == "old row"


def citation_row(index: int, **overrides) -> dict:
    return {
        "citation_index": index,
        "chunk_id": str(uuid.uuid5(uuid.NAMESPACE_OID, str(index))),
        "excerpt": f"Quote {index}",
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "form": "10-K",
        "filing_date": "2024-11-01",
        "page": "24",
        "section": "Item 7. MD&A",
        "chunk": {"document": {"fiscal_year": 2024}},
        **overrides,
    }


def test_saved_citations_come_back_in_order_with_the_live_stream_field_names():
    restored = row_to_history_message(
        {
            "id": uuid.uuid4(),
            "role": "assistant",
            "parts": [{"type": "text", "text": "Up [1], then down [2]."}],
            "citations": [citation_row(2, page=None), citation_row(1)],
        }
    )

    citations_part, text_part = restored.model_dump(mode="json", by_alias=True)["parts"]
    assert text_part == {"type": "text", "text": "Up [1], then down [2]."}
    assert citations_part["type"] == "data-citations"
    first, second = citations_part["data"]["citations"]
    assert first == {
        "index": 1,
        "chunkId": citation_row(1)["chunk_id"],
        "quote": "Quote 1",
        "ticker": "AAPL",
        "companyName": "Apple Inc.",
        "form": "10-K",
        "fiscalYear": 2024,
        "filingDate": "2024-11-01",
        "page": "24",
        "section": "Item 7. MD&A",
    }
    assert (second["index"], second["page"]) == (2, None)


def test_title_is_trimmed_and_capped():
    assert title_from_text("  What is revenue?  ") == "What is revenue?"
    assert len(title_from_text("y" * 1000)) == MAX_TITLE_LENGTH
    assert title_from_text("   ") == DEFAULT_THREAD_TITLE
