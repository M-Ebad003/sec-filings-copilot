"""Chunk each filing's Markdown, embed the chunks with Gemini, and save them.

Run from backend/:
  uv run python -m ingest.chunk_and_embed --dry-run   # chunk data/markdown only: no Gemini, no database
  uv run python -m ingest.chunk_and_embed             # embed + save every filing not yet ingested
  uv run python -m ingest.chunk_and_embed --tokens-per-minute 0   # paid tier: no pacing

Resumable: a filing is marked done (ingested_at) in the same transaction that saves its
chunks, so a crashed run just continues from the next unfinished filing.
"""

import argparse
import statistics
import time
import uuid
from datetime import UTC, date, datetime
from typing import Any

from google import genai
from sqlalchemy import Engine, create_engine, delete, insert, select, text, update
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import DocumentChunk, SourceDocument
from ingest.chunking import Chunk, chunk_filing
from ingest.embeddings import FREE_TIER_TOKENS_PER_MINUTE, embed_documents, make_client
from ingest.load_source_documents import COMPANY_NAMES, MARKDOWN_DIR, read_manifest

# Rows per INSERT: each row carries 1,536 numbers and updates two search indexes.
INSERT_BATCH_ROWS = 50
# Supabase's default statement timeout is too short for saving a whole filing.
SAVE_STATEMENT_TIMEOUT = "10min"


def chunk_header(
    company_name: str | None, ticker: str, form: str, fiscal_year: int | None
) -> str:
    parts = [company_name or ticker, form]
    if fiscal_year:
        parts.append(f"Fiscal {fiscal_year}")
    return " · ".join(parts)


def chunk_metadata(
    *,
    ticker: str,
    company_name: str | None,
    form: str,
    fiscal_year: int | None,
    filing_date: date,
) -> dict[str, Any]:
    # Copied onto every chunk so searches can filter ("only Apple, 2024") without a join.
    return {
        "ticker": ticker,
        "company_name": company_name,
        "form": form,
        "fiscal_year": fiscal_year,
        "filing_date": filing_date.isoformat(),
    }


def chunks_for(document: SourceDocument) -> list[Chunk]:
    header = chunk_header(
        document.company_name, document.ticker, document.form, document.fiscal_year
    )
    return chunk_filing(document.markdown_content or "", header)


def ingest_document(
    engine: Engine,
    client: genai.Client,
    document_id: uuid.UUID,
    tokens_per_minute: int | None,
) -> int:
    # Short sessions only: an idle connection held through minutes of embedding gets
    # dropped by the network, so read, close, embed, then reconnect to write.
    with Session(engine) as session:
        document = session.get_one(SourceDocument, document_id)
        chunks = chunks_for(document)
        metadata = chunk_metadata(
            ticker=document.ticker,
            company_name=document.company_name,
            form=document.form,
            fiscal_year=document.fiscal_year,
            filing_date=document.filing_date,
        )

    started = time.perf_counter()
    vectors = embed_documents(
        client,
        [chunk.text for chunk in chunks],
        model=settings.embedding_model,
        dimensions=settings.embedding_dimensions,
        tokens_per_minute=tokens_per_minute,
    )

    embedded = time.perf_counter()
    rows = [
        {
            "document_id": document_id,
            "chunk_index": chunk.index,
            "section": chunk.section,
            "page": chunk.page,
            "text": chunk.text,
            "token_count": chunk.token_count,
            "embedding": vector,
            "chunk_metadata": metadata,
        }
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]

    with Session(engine) as session:
        # LOCAL: applies to this transaction only, nothing else in the database.
        session.execute(
            text(f"SET LOCAL statement_timeout = '{SAVE_STATEMENT_TIMEOUT}'")
        )
        # Leftovers from a crashed earlier run would clash on (document_id, chunk_index).
        session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        # Plain bulk inserts: no new rows sent back, unlike adding ORM objects.
        for start in range(0, len(rows), INSERT_BATCH_ROWS):
            session.execute(
                insert(DocumentChunk), rows[start : start + INSERT_BATCH_ROWS]
            )
        session.execute(
            update(SourceDocument)
            .where(SourceDocument.id == document_id)
            .values(ingested_at=datetime.now(UTC))
        )
        session.commit()
    print(
        f"    embed {embedded - started:.0f}s, save {time.perf_counter() - embedded:.0f}s"
    )
    return len(chunks)


def run(tokens_per_minute: int | None) -> None:
    # pre_ping checks a pooled connection is still alive before reusing it.
    engine = create_engine(settings.sqlalchemy_database_url, pool_pre_ping=True)
    client = make_client(settings.gemini_api_key.get_secret_value())
    with Session(engine) as session:
        pending = session.execute(
            select(SourceDocument.id, SourceDocument.ticker, SourceDocument.fiscal_year)
            .where(SourceDocument.ingested_at.is_(None))
            .order_by(SourceDocument.ticker, SourceDocument.fiscal_year)
        ).all()
    print(f"{len(pending)} filing(s) to ingest")
    for document_id, ticker, fiscal_year in pending:
        count = ingest_document(engine, client, document_id, tokens_per_minute)
        print(f"  {ticker} {fiscal_year}: {count} chunks saved")


def dry_run() -> None:
    """Chunk the local Markdown files and print sizes, with no API calls and no database."""
    all_tokens: list[int] = []
    for filing in read_manifest(MARKDOWN_DIR):
        markdown = (MARKDOWN_DIR / filing["local_path"]).read_text(encoding="utf-8")
        fiscal_year = date.fromisoformat(filing["report_date"]).year
        header = chunk_header(
            COMPANY_NAMES.get(filing["ticker"]),
            filing["ticker"],
            filing["form"],
            fiscal_year,
        )
        chunks = chunk_filing(markdown, header)
        tokens = [chunk.token_count for chunk in chunks]
        sections = {chunk.section for chunk in chunks if chunk.section}
        paged = sum(1 for chunk in chunks if chunk.page)
        all_tokens.extend(tokens)
        print(
            f"{filing['ticker']:5} {fiscal_year}  {len(chunks):4} chunks  "
            f"{len(sections):2} sections  {paged * 100 // len(chunks):3}% with page  "
            f"tokens min/median/max "
            f"{min(tokens)}/{int(statistics.median(tokens))}/{max(tokens)}"
        )
    print(f"TOTAL {len(all_tokens)} chunks, ~{sum(all_tokens):,} tokens to embed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="chunk local files only")
    parser.add_argument(
        "--tokens-per-minute",
        type=int,
        default=FREE_TIER_TOKENS_PER_MINUTE,
        help="pace Gemini requests to this rate; 0 = no pacing (paid tier)",
    )
    args = parser.parse_args()
    if args.dry_run:
        dry_run()
    else:
        run(args.tokens_per_minute or None)
