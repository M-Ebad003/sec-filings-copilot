"""Try a search from the terminal (embeds with Gemini, reads the database).

Run from backend/:
  uv run python -m app.retrieval "How did Services revenue change?" --ticker AAPL --year 2024
"""

import argparse
import textwrap

from sqlalchemy.orm import Session

from app.database.session import engine
from app.retrieval.embeddings import make_query_client
from app.retrieval.retriever import TOP_K, search_filings
from app.retrieval.types import RetrievedPassage, SearchFilters

PREVIEW_CHARS = 300


def describe(rank: int, passage: RetrievedPassage) -> str:
    page = f"p.{passage.page}" if passage.page else "no page"
    preview = textwrap.shorten(passage.text, PREVIEW_CHARS)
    return (
        f"#{rank}  score {passage.score:.4f}  {passage.ticker} FY{passage.fiscal_year}  "
        f"{page}  {passage.section or ''}\n"
        f"    {preview}\n"
        f"    + {len(passage.neighbors)} neighbour chunk(s)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--ticker")
    parser.add_argument("--year", type=int, action="append", default=[])
    parser.add_argument("--top-k", type=int, default=TOP_K)
    args = parser.parse_args()

    filters = SearchFilters(ticker=args.ticker, fiscal_years=tuple(args.year))
    with Session(engine) as session:
        passages = search_filings(
            session,
            make_query_client(),
            args.question,
            filters=filters,
            top_k=args.top_k,
        )
    if not passages:
        print("No matching passages.")
    for rank, passage in enumerate(passages, start=1):
        print(describe(rank, passage))


if __name__ == "__main__":
    main()
