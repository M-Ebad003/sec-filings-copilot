"""Data shapes passed between the retrieval steps."""

import uuid
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class SearchFilters:
    """Narrows both searches. Unset fields don't filter; set ones are ANDed."""

    ticker: str | None = None
    fiscal_years: tuple[int, ...] = ()
    form: str | None = None


@dataclass(frozen=True, slots=True)
class ChunkRef:
    """A search hit: enough to rank it and to find the chunks next to it."""

    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int


@dataclass(frozen=True, slots=True)
class RetrievedPassage:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    text: str
    page: str | None
    section: str | None
    ticker: str
    company_name: str | None
    form: str
    fiscal_year: int | None
    filing_date: date
    accession_number: str
    # RRF score; 0.0 for neighbours, which were added for context, not found by search.
    score: float
    neighbors: tuple["RetrievedPassage", ...] = ()
