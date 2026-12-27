"""The SQL behind retrieval: vector search, keyword search, and loading chunks."""

import uuid
from collections.abc import Iterable

from sqlalchemy import ColumnElement, Row, Select, Text, cast, func, select, tuple_
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from app.database.models import DocumentChunk, SourceDocument
from app.retrieval.types import ChunkRef, SearchFilters

# Must match the config in DocumentChunk.search_vector, or stems won't line up.
FTS_CONFIG = "english"
# pgvector's default hnsw.ef_search: the HNSW index returns at most this many rows.
PGVECTOR_DEFAULT_EF_SEARCH = 40


def _hit_columns() -> Select[tuple[uuid.UUID, uuid.UUID, int]]:
    return select(
        DocumentChunk.id, DocumentChunk.document_id, DocumentChunk.chunk_index
    ).join(SourceDocument, SourceDocument.id == DocumentChunk.document_id)


def _apply_filters[S: Select](stmt: S, filters: SearchFilters | None) -> S:
    if filters is None:
        return stmt
    if filters.ticker is not None:
        stmt = stmt.where(SourceDocument.ticker == filters.ticker)
    if filters.fiscal_years:
        stmt = stmt.where(SourceDocument.fiscal_year.in_(filters.fiscal_years))
    if filters.form is not None:
        stmt = stmt.where(SourceDocument.form == filters.form)
    return stmt


def _to_refs(rows: Iterable[Row[tuple[uuid.UUID, uuid.UUID, int]]]) -> list[ChunkRef]:
    return [ChunkRef(id=row[0], document_id=row[1], chunk_index=row[2]) for row in rows]


def semantic_search_statement(
    query_vector: list[float], *, limit: int, filters: SearchFilters | None
) -> Select[tuple[uuid.UUID, uuid.UUID, int]]:
    distance = DocumentChunk.embedding.cosine_distance(query_vector)
    stmt = (
        _hit_columns()
        .where(DocumentChunk.embedding.is_not(None))
        .order_by(distance)
        .limit(limit)
    )
    return _apply_filters(stmt, filters)


def any_word_tsquery(question: str) -> ColumnElement[str]:
    """plainto_tsquery ANDs every word, so a full question rarely matches any chunk.

    Swapping & for | means "any of these words"; ts_rank then puts chunks that
    contain more of them first. Its output is already-stemmed lexemes, so the
    cast to tsquery is safe and doesn't re-stem them.
    """
    all_words = func.plainto_tsquery(FTS_CONFIG, question)
    return cast(func.replace(cast(all_words, Text), "&", "|"), TSQUERY)


def keyword_search_statement(
    question: str, *, limit: int, filters: SearchFilters | None
) -> Select[tuple[uuid.UUID, uuid.UUID, int]]:
    query = any_word_tsquery(question)
    stmt = (
        _hit_columns()
        .where(DocumentChunk.search_vector.op("@@")(query))
        .order_by(func.ts_rank(DocumentChunk.search_vector, query).desc())
        .limit(limit)
    )
    return _apply_filters(stmt, filters)


def semantic_search(
    session: Session,
    query_vector: list[float],
    *,
    limit: int,
    filters: SearchFilters | None = None,
) -> list[ChunkRef]:
    # Without these, HNSW returns at most 40 rows, and a filter (e.g. one ticker)
    # applied after the index scan can leave far fewer. Both last only for this transaction.
    ef_search = max(limit, PGVECTOR_DEFAULT_EF_SEARCH)
    session.execute(
        select(
            func.set_config("hnsw.ef_search", str(ef_search), True),
            func.set_config("hnsw.iterative_scan", "strict_order", True),
        )
    )
    stmt = semantic_search_statement(query_vector, limit=limit, filters=filters)
    return _to_refs(session.execute(stmt))


def keyword_search(
    session: Session,
    question: str,
    *,
    limit: int,
    filters: SearchFilters | None = None,
) -> list[ChunkRef]:
    stmt = keyword_search_statement(question, limit=limit, filters=filters)
    return _to_refs(session.execute(stmt))


def load_chunks_statement(keys: Iterable[tuple[uuid.UUID, int]]) -> Select:
    return (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            DocumentChunk.chunk_index,
            DocumentChunk.text,
            DocumentChunk.page,
            DocumentChunk.section,
            SourceDocument.ticker,
            SourceDocument.company_name,
            SourceDocument.form,
            SourceDocument.fiscal_year,
            SourceDocument.filing_date,
            SourceDocument.accession_number,
        )
        .join(SourceDocument, SourceDocument.id == DocumentChunk.document_id)
        # Uses the unique (document_id, chunk_index) index; one query for all hits + neighbours.
        .where(tuple_(DocumentChunk.document_id, DocumentChunk.chunk_index).in_(keys))
    )


def load_chunks(
    session: Session, keys: set[tuple[uuid.UUID, int]]
) -> dict[tuple[uuid.UUID, int], Row]:
    """Full chunk rows with their filing's details, keyed by (document_id, chunk_index)."""
    if not keys:
        return {}
    rows = session.execute(load_chunks_statement(sorted(keys)))
    return {(row.document_id, row.chunk_index): row for row in rows}
