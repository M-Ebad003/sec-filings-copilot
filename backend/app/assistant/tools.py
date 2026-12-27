"""The agent's one tool: search the filings, remembering every passage it shows the model."""

import asyncio
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic_ai import RunContext

from app.retrieval.types import RetrievedPassage, SearchFilters

# Fewer than the search default: each hit brings neighbours, and every passage is
# resent to the model on each later step, so tokens add up quickly.
AGENT_TOP_K = 6

# (question, filters, top_k) -> passages. Blocking (database + Gemini), so it runs in a thread.
SearchFn = Callable[[str, SearchFilters, int], list[RetrievedPassage]]


@dataclass
class AgentDeps:
    search: SearchFn
    # Every passage shown to the model this turn: the only chunks it may cite.
    retrieved: dict[uuid.UUID, RetrievedPassage] = field(default_factory=dict)


async def search_filings(
    ctx: RunContext[AgentDeps],
    query: str,
    ticker: str | None = None,
    fiscal_years: list[int] | None = None,
) -> str:
    """Search the 10-K filings. Returns passages, each with an id you can cite.

    Args:
        query: What to look for, ideally in the filing's own words, e.g. "Services net sales".
        ticker: Limit to one company: AAPL, AMZN, GOOGL, MSFT or NVDA. Leave out to search all.
        fiscal_years: Limit to these fiscal years, e.g. [2023, 2024]. Leave out for all years.
    """
    filters = SearchFilters(
        ticker=ticker.strip().upper() if ticker else None,
        fiscal_years=tuple(fiscal_years or ()),
    )
    hits = await asyncio.to_thread(ctx.deps.search, query, filters, AGENT_TOP_K)
    if not hits:
        return "No passages found. Try other words or fewer filters."

    blocks: list[str] = []
    for hit in hits:
        # Neighbours in reading order around the hit, so the text flows.
        for passage in sorted((hit, *hit.neighbors), key=lambda p: p.chunk_index):
            ctx.deps.retrieved[passage.chunk_id] = passage
            blocks.append(format_passage(passage))
    return "\n\n".join(blocks)


def format_passage(passage: RetrievedPassage) -> str:
    source = f"{passage.ticker} {passage.form} FY{passage.fiscal_year}"
    if passage.page:
        source += f", p.{passage.page}"
    if passage.section:
        source += f", {passage.section}"
    return (
        f'<passage id="{passage.chunk_id}" source="{source}">\n'
        f"{passage.text}\n"
        "</passage>"
    )
