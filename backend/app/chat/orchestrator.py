"""One chat turn: agent → citation check → save → stream the checked answer."""

import time
import uuid
from collections.abc import AsyncIterator
from functools import cache
from typing import Any

import structlog
from google import genai
from google.genai import errors as genai_errors
from pydantic_ai import Agent
from pydantic_ai.exceptions import (
    ModelQuotaExceededError,
    ModelRateLimitError,
    ModelUnavailableError,
    RunTimedOut,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.usage import RunUsage
from sqlalchemy.orm import Session
from supabase import AsyncClient

from app.assistant.agent import (
    RUN_TIMEOUT_SECONDS,
    USAGE_LIMITS,
    get_agent,
    history_messages,
)
from app.assistant.outputs import GroundedAnswer
from app.assistant.tools import AgentDeps, SearchFn
from app.chat import streaming
from app.config import settings
from app.database.chats import append_turn, citation_row
from app.database.models.message_role import MessageRole
from app.database.session import engine
from app.retrieval import retriever
from app.retrieval.embeddings import make_query_client
from app.retrieval.types import RetrievedPassage, SearchFilters
from app.schemas.chat import CitationResponse, ThreadResponse

logger = structlog.get_logger()

BUSY_MESSAGE = (
    "The AI service is busy right now (free tier). Wait a minute and try again."
)
DAILY_LIMIT_MESSAGE = (
    "Today's free AI limit is used up. It resets at midnight US Pacific time."
)
SLOW_MESSAGE = (
    "The AI service is answering very slowly right now (free tier). Try again shortly."
)
UNVERIFIED_MESSAGE = (
    "I couldn't write an answer whose citations check out. Try rephrasing the question."
)
TOO_LONG_MESSAGE = "That question needed too many steps. Try a narrower question."
FAILED_MESSAGE = "Something went wrong while answering. Please try again."
# Outside our control or already explained by the error itself, so no stack trace is logged.
EXPECTED_FAILURES = {
    BUSY_MESSAGE,
    DAILY_LIMIT_MESSAGE,
    SLOW_MESSAGE,
    TOO_LONG_MESSAGE,
}
# Gemini names the limit that was hit near the end of a long message.
MAX_LOGGED_ERROR_LENGTH = 1000


@cache
def _query_client() -> genai.Client:
    return make_query_client()


def search_corpus(
    question: str, filters: SearchFilters, top_k: int
) -> list[RetrievedPassage]:
    with Session(engine) as session:
        return retriever.search_filings(
            session, _query_client(), question, filters=filters, top_k=top_k
        )


def logged_search(
    search: SearchFn, log: structlog.typing.FilteringBoundLogger
) -> SearchFn:
    """The same search, plus one log line saying what was searched and how long it took."""

    def run(query: str, filters: SearchFilters, top_k: int) -> list[RetrievedPassage]:
        started = time.perf_counter()
        hits = search(query, filters, top_k)
        log.info(
            "search_finished",
            query=query,
            ticker=filters.ticker,
            fiscal_years=filters.fiscal_years,
            hits=len(hits),
            seconds=round(time.perf_counter() - started, 1),
        )
        return hits

    return run


def search_status(args: dict[str, Any]) -> str:
    scope = " ".join(
        str(bit)
        for bit in (args.get("ticker"), *(args.get("fiscal_years") or ()))
        if bit
    )
    where = f"{scope} filings" if scope else "filings"
    return f"Searching {where}: {args.get('query', '')}"


def user_error(exc: Exception) -> str:
    """What the user sees. Details stay in the server log."""
    if isinstance(exc, ModelQuotaExceededError):
        return DAILY_LIMIT_MESSAGE
    overloaded = isinstance(exc, ModelRateLimitError | ModelUnavailableError) or (
        isinstance(exc, genai_errors.APIError) and exc.code in {429, 503}
    )
    if overloaded:
        return BUSY_MESSAGE
    if isinstance(exc, RunTimedOut):
        return SLOW_MESSAGE
    if isinstance(exc, UnexpectedModelBehavior):
        return UNVERIFIED_MESSAGE
    if isinstance(exc, UsageLimitExceeded):
        return TOO_LONG_MESSAGE
    return FAILED_MESSAGE


def citation_payload(
    index: int, quote: str, passage: RetrievedPassage
) -> dict[str, Any]:
    return CitationResponse(
        index=index,
        chunk_id=passage.chunk_id,
        quote=quote,
        ticker=passage.ticker,
        company_name=passage.company_name,
        form=passage.form,
        fiscal_year=passage.fiscal_year,
        filing_date=passage.filing_date,
        page=passage.page,
        section=passage.section,
    ).model_dump(mode="json", by_alias=True)


async def _run_agent(
    question: str,
    earlier: list[tuple[MessageRole, str]],
    deps: AgentDeps,
    usage: RunUsage,
) -> AsyncIterator[str | GroundedAnswer]:
    """A status event per search the agent starts, then its checked answer as the last item."""
    async with get_agent().iter(
        question,
        deps=deps,
        message_history=history_messages(earlier),
        usage_limits=USAGE_LIMITS,
        usage=usage,
        timeout=RUN_TIMEOUT_SECONDS,
    ) as run:
        async for node in run:
            if Agent.is_call_tools_node(node):
                for part in node.model_response.parts:
                    if (
                        isinstance(part, ToolCallPart)
                        and part.tool_name == "search_filings"
                    ):
                        yield streaming.status(search_status(part.args_as_dict()))
        if run.result is not None:
            yield run.result.output


def turn_stats(started: float, usage: RunUsage) -> dict[str, float]:
    return {
        "seconds": round(time.perf_counter() - started, 1),
        "model_requests": usage.requests,
        "searches": usage.tool_calls,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
    }


async def answer_turn(
    *,
    client: AsyncClient,
    thread: ThreadResponse,
    question: str,
    earlier: list[tuple[MessageRole, str]],
    search: SearchFn = search_corpus,
) -> AsyncIterator[str]:
    message_id = uuid.uuid4()
    # The question itself is never logged: it's the user's, and the thread id finds it.
    log = logger.bind(
        thread_id=str(thread.id), message_id=str(message_id), model=settings.chat_model
    )
    deps = AgentDeps(search=logged_search(search, log))
    usage = RunUsage()
    started = time.perf_counter()
    yield streaming.start(message_id)
    yield streaming.status("Reading your question")

    try:
        answer: GroundedAnswer | None = None
        async for item in _run_agent(question, earlier, deps, usage):
            if isinstance(item, GroundedAnswer):
                answer = item
            else:
                yield item
        if answer is None:
            raise UnexpectedModelBehavior("The agent finished without an answer.")

        cited = [(c, deps.retrieved[c.chunk_id]) for c in answer.citations]
        # Saved before any answer text is sent, so what the user sees is what's stored.
        await append_turn(
            client,
            thread=thread,
            question=question,
            assistant_message_id=message_id,
            reply=answer.answer,
            citations=[citation_row(c, passage) for c, passage in cited],
        )
    # The response has already started, so a failure can only be reported inside the stream.
    except Exception as exc:
        message = user_error(exc)
        log.error(
            "turn_failed",
            error=type(exc).__name__,
            detail=str(exc)[:MAX_LOGGED_ERROR_LENGTH],
            exc_info=message not in EXPECTED_FAILURES,
            **turn_stats(started, usage),
        )
        yield streaming.error(message)
        yield streaming.done()
        return

    log.info(
        "turn_finished",
        citations=len(cited),
        insufficient_evidence=answer.insufficient_evidence,
        **turn_stats(started, usage),
    )
    # Before the text, so [n] markers are clickable at once and a stopped answer keeps its sources.
    yield streaming.citations(
        [citation_payload(c.index, c.quote, passage) for c, passage in cited]
    )
    async for chunk in streaming.text(answer.answer):
        yield chunk
    yield streaming.finish()
    yield streaming.done()
