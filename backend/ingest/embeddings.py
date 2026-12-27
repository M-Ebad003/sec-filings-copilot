"""Gemini embeddings for stored passages (chunks)."""

import time
from collections.abc import Callable

from google import genai
from google.genai import types

from ingest.chunking import estimate_tokens

# Gemini accepts up to 100 texts per embedding request.
EMBED_BATCH_SIZE = 100
EMBED_TIMEOUT_MS = 60_000
# Retries rate limits (429) and server errors with backoff, which a long ingest run will hit.
EMBED_RETRY_ATTEMPTS = 6
# The free tier allows 30,000 tokens per minute. Stay at 80% of it, because Gemini
# counts tokens a little differently from our estimate.
FREE_TIER_TOKENS_PER_MINUTE = 24_000
SECONDS_PER_MINUTE = 60


def make_client(api_key: str) -> genai.Client:
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=EMBED_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=EMBED_RETRY_ATTEMPTS),
        ),
    )


def batches(texts: list[str], max_texts: int, max_tokens: int) -> list[list[str]]:
    """Consecutive groups with at most `max_texts` texts and about `max_tokens` tokens."""
    groups: list[list[str]] = []
    current: list[str] = []
    current_tokens = 0
    for text in texts:
        tokens = estimate_tokens(text)
        if current and (
            len(current) == max_texts or current_tokens + tokens > max_tokens
        ):
            groups.append(current)
            current, current_tokens = [], 0
        current.append(text)
        current_tokens += tokens
    if current:
        groups.append(current)
    return groups


def embed_documents(
    client: genai.Client,
    texts: list[str],
    *,
    model: str,
    dimensions: int,
    tokens_per_minute: int | None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[list[float]]:
    """One vector per text, in order.

    RETRIEVAL_DOCUMENT tells Gemini these are passages to be found; questions are
    embedded later with RETRIEVAL_QUERY, which Gemini pairs with these for better matches.
    `tokens_per_minute` paces requests to stay under a rate limit; None sends at full speed.
    """
    config = types.EmbedContentConfig(
        task_type="RETRIEVAL_DOCUMENT", output_dimensionality=dimensions
    )
    # Half a minute's allowance per request, so one batch never exceeds the limit alone.
    max_tokens = tokens_per_minute // 2 if tokens_per_minute else 10**9
    vectors: list[list[float]] = []
    for batch in batches(texts, EMBED_BATCH_SIZE, max_tokens):
        response = client.models.embed_content(
            model=model, contents=batch, config=config
        )
        vectors.extend(
            list(embedding.values or []) for embedding in response.embeddings or []
        )
        if tokens_per_minute:
            batch_tokens = sum(estimate_tokens(text) for text in batch)
            sleep(batch_tokens / tokens_per_minute * SECONDS_PER_MINUTE)

    # A short or wrong-sized answer would silently misalign chunks and vectors; stop instead.
    if len(vectors) != len(texts) or any(
        len(vector) != dimensions for vector in vectors
    ):
        raise ValueError(
            f"Expected {len(texts)} embeddings of size {dimensions}, got {len(vectors)}"
        )
    return vectors
