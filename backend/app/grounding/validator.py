"""Checks an answer's citations against the passages retrieved this turn, before anyone sees it.

Proves each quote is real and came from a passage the model was shown. It doesn't
judge whether the sentence around a marker says what the quote says.
"""

import re
import uuid
from collections.abc import Mapping

from app.assistant.outputs import GroundedAnswer
from app.retrieval.types import RetrievedPassage

_MARKER = re.compile(r"\[(\d+)\]")
_TABLE_PIPE = re.compile(r"\s*\|\s*")
# A word or two proves nothing ("the", "2024"); ask for a sentence or table row.
MIN_QUOTE_CHARS = 15
_PLAIN_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


def normalize(text: str) -> str:
    """Ignore differences in spacing, table-pipe padding and curly vs straight quotes."""
    text = _TABLE_PIPE.sub(" | ", text.translate(_PLAIN_QUOTES))
    return " ".join(text.split())


def _numbers(values: set[int]) -> str:
    return ", ".join(f"[{value}]" for value in sorted(values))


def grounding_errors(
    answer: GroundedAnswer, retrieved: Mapping[uuid.UUID, RetrievedPassage]
) -> list[str]:
    """Every problem found, worded so the model can fix them; empty means the answer passes."""
    if not answer.answer.strip():
        return ["The answer is empty."]

    errors: list[str] = []
    if not answer.citations and not answer.insufficient_evidence:
        errors.append(
            "Cite at least one passage, or set insufficient_evidence to true."
        )

    indexes = [citation.index for citation in answer.citations]
    if len(indexes) != len(set(indexes)):
        errors.append("Each citation index may appear only once in citations.")
    markers = {int(number) for number in _MARKER.findall(answer.answer)}
    if missing := markers - set(indexes):
        errors.append(f"Markers {_numbers(missing)} have no entry in citations.")
    if unused := set(indexes) - markers:
        errors.append(f"Citations {_numbers(unused)} have no marker in the answer.")

    for citation in answer.citations:
        passage = retrieved.get(citation.chunk_id)
        quote = normalize(citation.quote)
        if passage is None:
            errors.append(
                f"[{citation.index}] cites {citation.chunk_id}, which no search returned."
            )
        elif len(quote) < MIN_QUOTE_CHARS:
            errors.append(
                f"[{citation.index}] quote is too short; copy a full sentence or table row."
            )
        elif quote not in normalize(passage.text):
            errors.append(
                f"[{citation.index}] quote is not copied exactly from passage "
                f"{citation.chunk_id}."
            )
    return errors
