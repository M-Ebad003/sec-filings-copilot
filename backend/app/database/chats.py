"""Chat threads and messages. Every call takes a per-user client, so RLS enforces ownership."""

import uuid
from typing import Any

from supabase import AsyncClient

from app.assistant.outputs import Citation
from app.chat.messages import (
    DEFAULT_THREAD_TITLE,
    row_to_history_message,
    title_from_text,
)
from app.retrieval.types import RetrievedPassage
from app.schemas.chat import HistoryMessage, ThreadResponse

THREAD_COLUMNS = "id,title,created_at,updated_at"
# Citations are embedded, so a whole thread loads in one request. The fiscal year isn't
# copied onto the citation row, so it comes from the filing itself.
MESSAGE_COLUMNS = (
    "id,role,content,parts,"
    "citations:message_citations("
    "citation_index,chunk_id,excerpt,ticker,company_name,form,filing_date,page,section,"
    "chunk:document_chunks(document:source_documents(fiscal_year)))"
)


async def list_threads(
    client: AsyncClient, user_id: uuid.UUID, limit: int
) -> list[ThreadResponse]:
    response = await (
        client.table("chat_threads")
        .select(THREAD_COLUMNS)
        .eq("user_id", str(user_id))
        .order("updated_at", desc=True)
        .limit(limit)
        .execute()
    )
    return [ThreadResponse.model_validate(row) for row in response.data]


async def create_thread(
    client: AsyncClient, user_id: uuid.UUID, title: str | None
) -> ThreadResponse:
    response = await (
        client.table("chat_threads")
        .insert({"user_id": str(user_id), "title": title or DEFAULT_THREAD_TITLE})
        .select(THREAD_COLUMNS)
        .execute()
    )
    return ThreadResponse.model_validate(response.data[0])


async def get_thread(
    client: AsyncClient, thread_id: uuid.UUID, user_id: uuid.UUID
) -> ThreadResponse | None:
    """None when the thread doesn't exist or belongs to someone else (RLS hides it)."""
    response = await (
        client.table("chat_threads")
        .select(THREAD_COLUMNS)
        .eq("id", str(thread_id))
        .eq("user_id", str(user_id))
        .limit(1)
        .execute()
    )
    return ThreadResponse.model_validate(response.data[0]) if response.data else None


async def delete_thread(
    client: AsyncClient, thread_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    """False when nothing was deleted, i.e. the thread isn't the caller's."""
    response = await (
        client.table("chat_threads")
        .delete()
        .eq("id", str(thread_id))
        .eq("user_id", str(user_id))
        .select("id")
        .execute()
    )
    return bool(response.data)


async def load_messages(
    client: AsyncClient, thread_id: uuid.UUID
) -> list[HistoryMessage]:
    response = await (
        client.table("chat_messages")
        .select(MESSAGE_COLUMNS)
        .eq("thread_id", str(thread_id))
        .order("sequence")
        .execute()
    )
    return [row_to_history_message(row) for row in response.data]


async def append_turn(
    client: AsyncClient,
    *,
    thread: ThreadResponse,
    question: str,
    assistant_message_id: uuid.UUID,
    reply: str,
    citations: list[dict[str, Any]],
) -> None:
    """Save the question, the reply and its citations in one transaction: all or nothing."""
    is_untitled = thread.title == DEFAULT_THREAD_TITLE
    # The SQL lives in the append_chat_turn migration.
    await client.rpc(
        "append_chat_turn",
        {
            "p_thread_id": str(thread.id),
            "p_question": question,
            "p_answer_id": str(assistant_message_id),
            "p_answer": reply,
            "p_citations": citations,
            "p_new_title": title_from_text(question) if is_untitled else None,
        },
    ).execute()


def citation_row(citation: Citation, passage: RetrievedPassage) -> dict[str, Any]:
    """Filing details are copied in, so the citation still reads right if the filing changes."""
    return {
        "chunk_id": str(passage.chunk_id),
        "citation_index": citation.index,
        "excerpt": citation.quote,
        "ticker": passage.ticker,
        "company_name": passage.company_name,
        "form": passage.form,
        "filing_date": passage.filing_date.isoformat(),
        "page": passage.page,
        "section": passage.section,
    }
