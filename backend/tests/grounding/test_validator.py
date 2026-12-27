import uuid
from datetime import date

import pytest

from app.assistant.outputs import Citation, GroundedAnswer
from app.grounding.validator import grounding_errors, normalize
from app.retrieval.types import RetrievedPassage

TEXT = (
    "Services net sales increased during 2024 compared to 2023 due primarily to "
    "higher net sales from advertising, the App Store and cloud services.\n"
    "| Services | $96,169 | 13% | $85,200 |\n"
    "The Company’s gross margin varies."
)


def passage(text: str = TEXT) -> RetrievedPassage:
    return RetrievedPassage(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=3,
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


SOURCE = passage()
RETRIEVED = {SOURCE.chunk_id: SOURCE}
GOOD_QUOTE = "Services net sales increased during 2024 compared to 2023"


def answer(
    text: str, *citations: Citation, insufficient: bool = False
) -> GroundedAnswer:
    return GroundedAnswer(
        answer=text, citations=list(citations), insufficient_evidence=insufficient
    )


def cite(index: int, quote: str = GOOD_QUOTE, chunk_id: uuid.UUID = SOURCE.chunk_id):
    return Citation(index=index, chunk_id=chunk_id, quote=quote)


def test_an_answer_with_real_quotes_passes():
    result = answer("Services grew [1].", cite(1))

    assert grounding_errors(result, RETRIEVED) == []


@pytest.mark.parametrize(
    "quote",
    [
        "Services net sales   increased during 2024\ncompared to 2023",  # spacing
        "Services|$96,169|13%",  # table pipes without padding
        "The Company's gross margin varies.",  # straight apostrophe for a curly one
    ],
)
def test_formatting_differences_still_match(quote):
    assert grounding_errors(answer("X [1].", cite(1, quote)), RETRIEVED) == []


def test_a_reworded_quote_fails():
    result = answer("X [1].", cite(1, "Services revenue went up in fiscal 2024"))

    [error] = grounding_errors(result, RETRIEVED)
    assert "not copied exactly" in error


def test_a_chunk_no_search_returned_fails():
    other = uuid.uuid4()

    [error] = grounding_errors(answer("X [1].", cite(1, chunk_id=other)), RETRIEVED)

    assert str(other) in error and "no search returned" in error


def test_a_one_word_quote_fails():
    [error] = grounding_errors(answer("X [1].", cite(1, "Services")), RETRIEVED)

    assert "too short" in error


def test_markers_and_citations_must_match_both_ways():
    result = answer("A [1]. B [3].", cite(1), cite(2))

    errors = grounding_errors(result, RETRIEVED)

    assert "Markers [3] have no entry in citations." in errors
    assert "Citations [2] have no marker in the answer." in errors


def test_duplicate_indexes_fail():
    errors = grounding_errors(answer("A [1].", cite(1), cite(1)), RETRIEVED)

    assert "Each citation index may appear only once in citations." in errors


def test_a_claim_without_citations_needs_the_insufficient_flag():
    assert grounding_errors(answer("Revenue was huge."), RETRIEVED) == [
        "Cite at least one passage, or set insufficient_evidence to true."
    ]
    assert grounding_errors(answer("Not in the filings.", insufficient=True), {}) == []


def test_insufficient_answers_may_still_cite_partial_evidence():
    result = answer("Only 2024 is covered [1].", cite(1), insufficient=True)

    assert grounding_errors(result, RETRIEVED) == []


def test_an_empty_answer_fails():
    assert grounding_errors(answer("  "), RETRIEVED) == ["The answer is empty."]


def test_normalize_collapses_spacing_pipes_and_curly_quotes():
    assert normalize("|  A|B  |\n“x”’") == '| A | B | "x"\''
