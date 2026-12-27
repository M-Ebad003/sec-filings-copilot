"""Load the Docling Markdown filings in data/markdown into source_documents.

Run from backend/:  uv run python -m ingest.load_source_documents
Safe to re-run: filings already in the table (same accession number) are skipped.
"""

import json
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import SourceDocument

MARKDOWN_DIR = Path(__file__).resolve().parents[2] / "data" / "markdown"

# The SEC manifest has no company names, and the UI shows them on every citation.
COMPANY_NAMES = {
    "AAPL": "Apple Inc.",
    "MSFT": "Microsoft Corporation",
    "NVDA": "NVIDIA Corporation",
    "AMZN": "Amazon.com, Inc.",
    "GOOGL": "Alphabet Inc.",
}


def read_manifest(markdown_dir: Path) -> list[dict[str, Any]]:
    manifest_path = markdown_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Missing {manifest_path}. Run `uv run data/convert_to_markdown.py` first."
        )
    filings = json.loads(manifest_path.read_text(encoding="utf-8")).get("filings")
    if not filings:
        raise ValueError(f"No filings listed in {manifest_path}")
    return filings


def new_filings(
    filings: list[dict[str, Any]], existing_accessions: set[str]
) -> list[dict[str, Any]]:
    return [f for f in filings if f["accession_number"] not in existing_accessions]


def document_fields(filing: dict[str, Any], markdown_dir: Path) -> dict[str, Any]:
    report_date = date.fromisoformat(filing["report_date"])
    return {
        "ticker": filing["ticker"],
        "cik": filing["cik"],
        "company_name": COMPANY_NAMES.get(filing["ticker"]),
        "form": filing["form"],
        "filing_date": date.fromisoformat(filing["filing_date"]),
        "report_date": report_date,
        # The year the period ends, which is how companies name it (NVIDIA's Jan 2025 = FY2025).
        "fiscal_year": report_date.year,
        "accession_number": filing["accession_number"],
        "primary_document": filing["primary_document"],
        "source_url": filing["source_url"],
        "markdown_content": (markdown_dir / filing["local_path"]).read_text(
            encoding="utf-8"
        ),
        # Set later, once the filing is chunked and embedded.
        "ingested_at": None,
    }


def load_source_documents(session: Session, markdown_dir: Path) -> tuple[int, int]:
    """Insert filings not yet in the table. Returns (inserted, skipped)."""
    filings = read_manifest(markdown_dir)
    accessions = [filing["accession_number"] for filing in filings]
    # One query for all of them, instead of one lookup per filing.
    existing = set(
        session.scalars(
            select(SourceDocument.accession_number).where(
                SourceDocument.accession_number.in_(accessions)
            )
        )
    )
    to_insert = new_filings(filings, existing)
    session.add_all(
        SourceDocument(**document_fields(filing, markdown_dir)) for filing in to_insert
    )
    session.commit()
    return len(to_insert), len(filings) - len(to_insert)


if __name__ == "__main__":
    engine = create_engine(settings.sqlalchemy_database_url)
    with Session(engine) as session:
        inserted, skipped = load_source_documents(session, MARKDOWN_DIR)
    print(f"Loaded source documents: {inserted} inserted, {skipped} skipped")
