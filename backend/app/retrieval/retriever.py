"""Hybrid retrieval: question → semantic + keyword search → RRF → passages with neighbours."""

import uuid

from google import genai
from sqlalchemy import Row
from sqlalchemy.orm import Session

from app.retrieval.embeddings import embed_query
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.queries import keyword_search, load_chunks, semantic_search
from app.retrieval.types import ChunkRef, RetrievedPassage, SearchFilters

# Hits taken from each search before fusion; more gives RRF more overlap to work with.
CANDIDATE_K = 50
# Passages returned after fusion.
TOP_K = 10
# Chunks before and after each hit, so text cut at a chunk edge stays readable.
NEIGHBOR_RADIUS = 1

ChunkKey = tuple[uuid.UUID, int]


def search_filings(
    session: Session,
    client: genai.Client,
    question: str,
    *,
    filters: SearchFilters | None = None,
    top_k: int = TOP_K,
    candidate_k: int = CANDIDATE_K,
    neighbor_radius: int = NEIGHBOR_RADIUS,
) -> list[RetrievedPassage]:
    """Best passages for `question`, best first, each with its neighbouring chunks."""
    question = question.strip()
    if not question:
        return []

    # Embed before touching the database, so no connection sits idle during the API call.
    query_vector = embed_query(client, question)
    semantic = semantic_search(
        session, query_vector, limit=candidate_k, filters=filters
    )
    keyword = keyword_search(session, question, limit=candidate_k, filters=filters)
    fused = reciprocal_rank_fusion([semantic, keyword])[:top_k]
    if not fused:
        return []

    hits = [ref for ref, _ in fused]
    rows = load_chunks(session, _keys_to_load(hits, neighbor_radius))
    return _passages(fused, rows, neighbor_radius)


def _keys_to_load(hits: list[ChunkRef], radius: int) -> set[ChunkKey]:
    return {
        (hit.document_id, hit.chunk_index + offset)
        for hit in hits
        for offset in range(-radius, radius + 1)
        if hit.chunk_index + offset >= 0
    }


def _passages(
    fused: list[tuple[ChunkRef, float]],
    rows: dict[ChunkKey, Row],
    radius: int,
) -> list[RetrievedPassage]:
    # A chunk appears once: as a hit, or as the neighbour of the first hit that reached it.
    shown: set[ChunkKey] = {(hit.document_id, hit.chunk_index) for hit, _ in fused}
    passages: list[RetrievedPassage] = []
    for hit, score in fused:
        row = rows.get((hit.document_id, hit.chunk_index))
        if row is None:  # deleted by a re-ingest between the search and this load
            continue
        neighbors: list[RetrievedPassage] = []
        for offset in range(-radius, radius + 1):
            key = (hit.document_id, hit.chunk_index + offset)
            if offset == 0 or key in shown or key not in rows:
                continue
            shown.add(key)
            neighbors.append(_to_passage(rows[key], score=0.0))
        passages.append(_to_passage(row, score=score, neighbors=tuple(neighbors)))
    return passages


def _to_passage(
    row: Row, *, score: float, neighbors: tuple[RetrievedPassage, ...] = ()
) -> RetrievedPassage:
    return RetrievedPassage(
        chunk_id=row.id,
        document_id=row.document_id,
        chunk_index=row.chunk_index,
        text=row.text,
        page=row.page,
        section=row.section,
        ticker=row.ticker,
        company_name=row.company_name,
        form=row.form,
        fiscal_year=row.fiscal_year,
        filing_date=row.filing_date,
        accession_number=row.accession_number,
        score=score,
        neighbors=neighbors,
    )
