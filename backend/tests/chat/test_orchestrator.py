import asyncio
import json
import uuid
from dataclasses import replace
from datetime import date

import pytest
from google.genai import errors as genai_errors
from pydantic_ai.exceptions import (
    ModelQuotaExceededError,
    ModelUnavailableError,
    RunTimedOut,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from structlog.testing import capture_logs

from app.assistant.agent import build_agent
from app.chat import orchestrator, streaming
from app.database.models.message_role import MessageRole
from app.retrieval.types import RetrievedPassage
from app.schemas.chat import ThreadResponse

DOC = uuid.uuid4()
QUOTE = "Services net sales increased during 2024 compared to 2023"
THREAD = ThreadResponse(
    id=uuid.uuid4(),
    title="New chat",
    created_at="2026-12-20T10:00:00Z",
    updated_at="2026-12-20T10:00:00Z",
)


def passage(index: int, text: str) -> RetrievedPassage:
    return RetrievedPassage(
        chunk_id=uuid.uuid5(DOC, str(index)),
        document_id=DOC,
        chunk_index=index,
        text=text,
        page="24",
        section="Item 7. MD&A",
        ticker="AAPL",
        company_name="Apple Inc.",
        form="10-K",
        fiscal_year=2024,
        filing_date=date(2024, 11, 1),
        accession_number="0000320193-24-000123",
        score=0.03,
    )


HIT = replace(passage(5, f"{QUOTE}."), neighbors=(passage(6, "After."),))


def model(quote: str = QUOTE) -> FunctionModel:
    calls = []

    def respond(messages, info):
        calls.append(info)
        if len(calls) == 1:  # first call: search
            args = {
                "query": "Services net sales",
                "ticker": "AAPL",
                "fiscal_years": [2024],
            }
            return ModelResponse(parts=[ToolCallPart("search_filings", args)])
        answer = {
            "answer": "Services net sales grew in 2024 [1].",
            "citations": [{"index": 1, "chunk_id": str(HIT.chunk_id), "quote": quote}],
        }
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])

    return FunctionModel(respond)


@pytest.fixture
def saved(monkeypatch) -> list[dict]:
    calls: list[dict] = []

    async def append_turn(client, **kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(orchestrator, "append_turn", append_turn)
    monkeypatch.setattr(streaming, "STREAM_WORD_DELAY_SECONDS", 0)
    return calls


def run_turn(monkeypatch, agent_model, search=lambda q, f, k: [HIT]) -> list:
    monkeypatch.setattr(orchestrator, "get_agent", lambda: build_agent(agent_model))

    async def collect():
        turn = orchestrator.answer_turn(
            client=object(),
            thread=THREAD,
            question="How did Services change?",
            earlier=[(MessageRole.USER, "Hi"), (MessageRole.ASSISTANT, "Hello")],
            search=search,
        )
        return [chunk async for chunk in turn]

    chunks = asyncio.run(collect())
    assert chunks[-1] == "data: [DONE]\n\n"
    return [json.loads(chunk.removeprefix("data: ")) for chunk in chunks[:-1]]


def test_a_turn_streams_status_then_citations_and_the_checked_answer(
    monkeypatch, saved
):
    events = run_turn(monkeypatch, model())

    types = [event["type"] for event in events]
    assert types[:4] == ["start", "data-status", "data-status", "data-citations"]
    assert types[4] == "text-start"
    assert types[-2:] == ["text-end", "finish"]
    assert (
        events[2]["data"]["message"]
        == "Searching AAPL 2024 filings: Services net sales"
    )
    text = "".join(e["delta"] for e in events if e["type"] == "text-delta")
    assert text == "Services net sales grew in 2024 [1]."

    [citation] = events[3]["data"]["citations"]
    assert citation == {
        "index": 1,
        "chunkId": str(HIT.chunk_id),
        "quote": QUOTE,
        "ticker": "AAPL",
        "companyName": "Apple Inc.",
        "form": "10-K",
        "fiscalYear": 2024,
        "filingDate": "2024-11-01",
        "page": "24",
        "section": "Item 7. MD&A",
    }


def test_the_turn_is_saved_with_its_citations_under_the_streamed_message_id(
    monkeypatch, saved
):
    events = run_turn(monkeypatch, model())

    [save] = saved
    assert save["assistant_message_id"] == uuid.UUID(events[0]["messageId"])
    assert save["question"] == "How did Services change?"
    assert save["reply"] == "Services net sales grew in 2024 [1]."
    [row] = save["citations"]
    assert row["chunk_id"] == str(HIT.chunk_id) and row["excerpt"] == QUOTE


def test_an_answer_that_fails_the_check_is_never_shown_or_saved(monkeypatch, saved):
    events = run_turn(monkeypatch, model(quote="Services revenue soared to a record"))

    assert saved == []
    assert "text-delta" not in [event["type"] for event in events]
    assert events[-1] == {"type": "error", "errorText": orchestrator.UNVERIFIED_MESSAGE}


def test_a_failing_search_becomes_an_error_event(monkeypatch, saved):
    def broken_search(question, filters, top_k):
        raise genai_errors.ClientError(429, {"error": {"message": "quota"}})

    events = run_turn(monkeypatch, model(), search=broken_search)

    assert saved == []
    assert events[-1] == {"type": "error", "errorText": orchestrator.BUSY_MESSAGE}


@pytest.mark.parametrize(
    ("exc", "message"),
    [
        (genai_errors.ClientError(429, {}), orchestrator.BUSY_MESSAGE),
        (genai_errors.ServerError(503, {}), orchestrator.BUSY_MESSAGE),
        (ModelUnavailableError("gemini", "high demand"), orchestrator.BUSY_MESSAGE),
        (
            ModelQuotaExceededError("gemini", "20 a day"),
            orchestrator.DAILY_LIMIT_MESSAGE,
        ),
        (RunTimedOut("timed out"), orchestrator.SLOW_MESSAGE),
        (UnexpectedModelBehavior("bad"), orchestrator.UNVERIFIED_MESSAGE),
        (UsageLimitExceeded("too many"), orchestrator.TOO_LONG_MESSAGE),
        (RuntimeError("db down"), orchestrator.FAILED_MESSAGE),
    ],
)
def test_user_error_never_leaks_details(exc, message):
    assert orchestrator.user_error(exc) == message


def test_search_status_names_the_scope():
    assert orchestrator.search_status({"query": "capex"}) == "Searching filings: capex"
    assert (
        orchestrator.search_status(
            {"query": "capex", "ticker": "MSFT", "fiscal_years": [2024, 2025]}
        )
        == "Searching MSFT 2024 2025 filings: capex"
    )


def test_a_finished_turn_logs_its_searches_and_cost_but_not_the_question(
    monkeypatch, saved
):
    with capture_logs() as logs:
        run_turn(monkeypatch, model())

    search, finished = logs
    assert search["event"] == "search_finished"
    assert (search["ticker"], search["hits"]) == ("AAPL", 1)
    assert finished["event"] == "turn_finished"
    assert finished["thread_id"] == search["thread_id"] == str(THREAD.id)
    assert finished["model_requests"] == 2
    assert finished["searches"] == 1
    assert finished["citations"] == 1
    assert "How did Services change?" not in str(logs)


@pytest.mark.parametrize(
    ("exc", "has_stack_trace"),
    [
        (genai_errors.ClientError(429, {"error": {"message": "quota"}}), False),
        (RuntimeError("db down"), True),
    ],
)
def test_a_failed_turn_logs_the_cause(monkeypatch, saved, exc, has_stack_trace):
    def broken_search(question, filters, top_k):
        raise exc

    with capture_logs() as logs:
        run_turn(monkeypatch, model(), search=broken_search)

    [failed] = logs
    assert failed["event"] == "turn_failed" and failed["log_level"] == "error"
    assert failed["error"] == type(exc).__name__
    assert failed["model_requests"] == 1
    assert failed["exc_info"] is has_stack_trace
