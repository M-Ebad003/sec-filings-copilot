import asyncio
import uuid
from dataclasses import replace
from datetime import date

import pytest
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.assistant.agent import USAGE_LIMITS, build_agent, history_messages
from app.assistant.tools import AGENT_TOP_K, AgentDeps
from app.database.models.message_role import MessageRole
from app.retrieval.types import RetrievedPassage

DOC = uuid.uuid4()
QUOTE = "Services net sales increased during 2024 compared to 2023"


def passage(index: int, text: str = f"Chunk text. {QUOTE}.") -> RetrievedPassage:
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


HIT = replace(passage(5), neighbors=(passage(4, "Before."), passage(6, "After.")))


class FakeSearch:
    def __init__(self, hits: list[RetrievedPassage]):
        self.hits = hits
        self.calls: list[tuple] = []

    def __call__(self, question, filters, top_k):
        self.calls.append((question, filters, top_k))
        return self.hits


def final(
    info: AgentInfo, quote: str, chunk_id: uuid.UUID = HIT.chunk_id
) -> ModelResponse:
    args = {
        "answer": "Services net sales grew in 2024 [1].",
        "citations": [{"index": 1, "chunk_id": str(chunk_id), "quote": quote}],
    }
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, args)])


def scripted_model(*steps):
    """Each step is a function (messages, info) -> ModelResponse, used in order."""
    seen: list[list] = []

    def respond(messages, info):
        seen.append(messages)
        return steps[len(seen) - 1](messages, info)

    return FunctionModel(respond), seen


def search_step(args: dict):
    return lambda messages, info: ModelResponse(
        parts=[ToolCallPart("search_filings", args)]
    )


def run(model, search: FakeSearch, history=None):
    deps = AgentDeps(search=search)
    agent = build_agent(model)
    result = asyncio.run(
        agent.run(
            "How did Services change?",
            deps=deps,
            message_history=history,
            usage_limits=USAGE_LIMITS,
        )
    )
    return result.output, deps


def feedback(messages) -> str:
    """What the model was told after its last reply (retry notes arrive as tool results)."""
    return " ".join(str(getattr(part, "content", "")) for part in messages[-1].parts)


def last_parts(messages, kind):
    return [part for part in messages[-1].parts if isinstance(part, kind)]


def test_a_cited_answer_comes_back_after_a_search():
    model, seen = scripted_model(
        search_step(
            {"query": "Services net sales", "ticker": "aapl", "fiscal_years": [2024]}
        ),
        lambda messages, info: final(info, QUOTE),
    )
    search = FakeSearch([HIT])

    output, deps = run(model, search)

    assert output.citations[0].chunk_id == HIT.chunk_id
    [(question, filters, top_k)] = search.calls
    assert question == "Services net sales"
    assert (filters.ticker, filters.fiscal_years, top_k) == (
        "AAPL",
        (2024,),
        AGENT_TOP_K,
    )
    # The hit and both neighbours were shown, so all three may be cited.
    assert set(deps.retrieved) == {HIT.chunk_id, *(n.chunk_id for n in HIT.neighbors)}

    [tool_result] = last_parts(seen[1], ToolReturnPart)
    text = tool_result.content
    assert text.index("Before.") < text.index(QUOTE) < text.index("After.")
    assert (
        f'<passage id="{HIT.chunk_id}" source="AAPL 10-K FY2024, p.24, Item 7. MD&A">'
        in text
    )


def test_a_bad_quote_is_sent_back_and_the_fixed_answer_is_kept():
    model, seen = scripted_model(
        search_step({"query": "Services"}),
        lambda messages, info: final(info, "Services revenue soared to a record"),
        lambda messages, info: final(info, QUOTE),
    )

    output, _ = run(model, FakeSearch([HIT]))

    assert output.citations[0].quote == QUOTE
    retry = feedback(seen[2])
    assert "citation check failed" in retry
    assert "not copied exactly" in retry


def test_an_answer_that_never_passes_the_check_raises():
    always_bad = lambda messages, info: final(
        info, "Services revenue soared to a record"
    )
    model, _ = scripted_model(search_step({"query": "Services"}), *[always_bad] * 5)

    with pytest.raises(UnexpectedModelBehavior):
        run(model, FakeSearch([HIT]))


def test_citing_a_chunk_that_was_never_shown_is_rejected():
    model, seen = scripted_model(
        lambda messages, info: final(info, QUOTE, chunk_id=uuid.uuid4()),
        search_step({"query": "Services"}),
        lambda messages, info: final(info, QUOTE),
    )

    output, _ = run(model, FakeSearch([HIT]))

    assert output.citations[0].chunk_id == HIT.chunk_id
    assert "no search returned" in feedback(seen[1])


def test_an_empty_search_tells_the_model_to_try_again():
    model, seen = scripted_model(
        search_step({"query": "zebra farming"}),
        lambda messages, info: ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name,
                    {
                        "answer": "The filings don't cover this.",
                        "insufficient_evidence": True,
                    },
                )
            ]
        ),
    )

    output, deps = run(model, FakeSearch([]))

    assert output.insufficient_evidence and deps.retrieved == {}
    [tool_result] = last_parts(seen[1], ToolReturnPart)
    assert tool_result.content.startswith("No passages found.")


def test_history_keeps_the_last_ten_messages_and_starts_with_the_user():
    earlier = []
    for n in range(6):
        earlier += [(MessageRole.USER, f"q{n}"), (MessageRole.ASSISTANT, f"a{n}")]

    history = history_messages(earlier)

    assert len(history) == 10
    assert isinstance(history[0], ModelRequest)
    assert history[0].parts[0].content == "q1"
    assert history[-1].parts[0].content == "a5"


def test_history_drops_a_leading_assistant_message():
    earlier = [
        (MessageRole.ASSISTANT, "a0"),
        (MessageRole.USER, "q1"),
        (MessageRole.ASSISTANT, "a1"),
    ]

    history = history_messages(earlier)

    assert [part.content for message in history for part in message.parts] == [
        "q1",
        "a1",
    ]
