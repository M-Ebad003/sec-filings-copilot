"""Convert between AI SDK UI messages and `chat_messages` rows."""

from typing import Any

from fastapi import HTTPException, status

from app.database.models.message_role import MessageRole
from app.schemas.chat import (
    MAX_TITLE_LENGTH,
    CitationList,
    CitationResponse,
    CitationsPart,
    HistoryMessage,
    UIMessage,
)

DEFAULT_THREAD_TITLE = "New chat"
MAX_MESSAGE_LENGTH = 4000


def text_of(message: UIMessage) -> str:
    return "".join(part.text for part in message.parts)


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail
    )


def last_user_text(messages: list[UIMessage]) -> str:
    """The question to answer: the newest user message, trimmed. 422 if it's unusable."""
    user_message = next(
        (message for message in reversed(messages) if message.role == MessageRole.USER),
        None,
    )
    if user_message is None:
        raise _unprocessable("Request must include a user message")

    text = text_of(user_message).strip()
    if not text:
        raise _unprocessable("Message text is empty")
    if len(text) > MAX_MESSAGE_LENGTH:
        raise _unprocessable(f"Message is longer than {MAX_MESSAGE_LENGTH} characters")
    return text


def earlier_turns(messages: list[UIMessage]) -> list[tuple[MessageRole, str]]:
    """Text of the messages before the newest question, for the agent's conversation history."""
    last_user = max(
        (i for i, message in enumerate(messages) if message.role == MessageRole.USER),
        default=0,
    )
    turns = [
        (message.role, text_of(message).strip()) for message in messages[:last_user]
    ]
    return [(role, text) for role, text in turns if text]


def row_to_history_message(row: dict[str, Any]) -> HistoryMessage:
    # Fall back to `content` so a row saved without parts still shows its text.
    parts = row.get("parts") or [{"type": "text", "text": row.get("content") or ""}]
    message = UIMessage.model_validate(
        {"id": str(row["id"]), "role": row["role"], "parts": parts}
    )
    citations = sorted(
        (_row_to_citation(citation) for citation in row.get("citations") or []),
        key=lambda citation: citation.index,
    )
    citation_parts = (
        [CitationsPart(data=CitationList(citations=citations))] if citations else []
    )
    return HistoryMessage(
        id=message.id, role=message.role, parts=[*citation_parts, *message.parts]
    )


def _row_to_citation(row: dict[str, Any]) -> CitationResponse:
    return CitationResponse(
        index=row["citation_index"],
        chunk_id=row["chunk_id"],
        quote=row["excerpt"],
        ticker=row["ticker"],
        company_name=row["company_name"],
        form=row["form"],
        fiscal_year=row["chunk"]["document"]["fiscal_year"],
        filing_date=row["filing_date"],
        page=row["page"],
        section=row["section"],
    )


def title_from_text(text: str) -> str:
    return text.strip()[:MAX_TITLE_LENGTH] or DEFAULT_THREAD_TITLE
