"""Gemini embedding for live questions."""

from google import genai
from google.genai import types

from app.config import settings

# A user is waiting on this call, so fail fast instead of retrying like the ingest run does.
QUERY_EMBED_TIMEOUT_MS = 10_000
QUERY_EMBED_RETRY_ATTEMPTS = 2


def make_query_client() -> genai.Client:
    return genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            timeout=QUERY_EMBED_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=QUERY_EMBED_RETRY_ATTEMPTS),
        ),
    )


def embed_query(client: genai.Client, question: str) -> list[float]:
    """RETRIEVAL_QUERY pairs with the RETRIEVAL_DOCUMENT vectors stored at ingest."""
    response = client.models.embed_content(
        model=settings.embedding_model,
        contents=question,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=settings.embedding_dimensions,
        ),
    )
    embeddings = response.embeddings or []
    vector = list(embeddings[0].values or []) if embeddings else []
    # A wrong-sized vector would make pgvector error out, or search the wrong space.
    if len(vector) != settings.embedding_dimensions:
        raise ValueError(
            f"Expected a {settings.embedding_dimensions}-dim query embedding, got {len(vector)}"
        )
    return vector
