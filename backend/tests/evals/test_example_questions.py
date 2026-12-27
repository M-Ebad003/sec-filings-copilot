import asyncio
import uuid
from datetime import date

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from app.assistant.agent import build_agent
from app.retrieval.types import RetrievedPassage
from evals import example_questions as evals

QUOTE = "Services net sales increased during 2024"
PASSAGE = RetrievedPassage(
    chunk_id=uuid.uuid4(),
    document_id=uuid.uuid4(),
    chunk_index=0,
    text=f"{QUOTE} compared to 2023.",
    page="24",
    section=None,
    ticker="AAPL",
    company_name="Apple Inc.",
    form="10-K",
    fiscal_year=2024,
    filing_date=date(2024, 11, 1),
    accession_number="x",
    score=0.1,
)


@pytest.fixture(autouse=True)
def scripted_agent(monkeypatch):
    def respond(messages, info):
        if len(messages) == 1:
            return ModelResponse(
                parts=[ToolCallPart("search_filings", {"query": "Services"})]
            )
        answer = {
            "answer": "Services grew [1].",
            "citations": [
                {"index": 1, "chunk_id": str(PASSAGE.chunk_id), "quote": QUOTE}
            ],
        }
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])

    agent = build_agent(FunctionModel(respond))
    monkeypatch.setattr(evals, "get_agent", lambda: agent)


def test_the_brief_still_has_ten_numbered_questions():
    questions = evals.example_questions(evals.CLIENT_BRIEF.read_text(encoding="utf-8"))

    assert list(questions) == list(range(1, 11))


def test_a_section_shows_the_answer_with_its_sources():
    section = asyncio.run(
        evals.ask(3, "How did Services do?", lambda q, f, k: [PASSAGE])
    )

    assert section.startswith("## 3. How did Services do?")
    assert "Services grew [1]." in section
    assert f"[1] AAPL FY2024, p.24: “{QUOTE}”" in section


def test_a_failed_question_is_reported_not_raised():
    def broken(query, filters, top_k):
        raise RuntimeError("db down")

    section = asyncio.run(evals.ask(3, "How did Services do?", broken))

    assert "**FAILED** RuntimeError: db down" in section
