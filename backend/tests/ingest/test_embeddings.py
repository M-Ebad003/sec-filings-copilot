from types import SimpleNamespace

import pytest

from ingest.chunking import CHARS_PER_TOKEN
from ingest.embeddings import EMBED_BATCH_SIZE, batches, embed_documents

DIMENSIONS = 4


class FakeModels:
    """Records each embed_content call and answers with one vector per text."""

    def __init__(self, size: int = DIMENSIONS, drop_last: bool = False):
        self.calls: list[tuple[list[str], object]] = []
        self.size = size
        self.drop_last = drop_last

    def embed_content(self, *, model, contents, config):
        self.calls.append((contents, config))
        count = len(contents) - (1 if self.drop_last else 0)
        values = [float(len(self.calls))] * self.size
        return SimpleNamespace(embeddings=[SimpleNamespace(values=values)] * count)


def fake_client(**kwargs) -> SimpleNamespace:
    return SimpleNamespace(models=FakeModels(**kwargs))


def test_texts_are_sent_in_batches_and_vectors_keep_their_order():
    client = fake_client()
    texts = [f"chunk {n}" for n in range(EMBED_BATCH_SIZE * 2 + 5)]

    vectors = embed_documents(
        client, texts, model="m", dimensions=DIMENSIONS, tokens_per_minute=None
    )

    assert [len(contents) for contents, _ in client.models.calls] == [100, 100, 5]
    assert len(vectors) == len(texts)
    assert vectors[0][0] == 1.0 and vectors[-1][0] == 3.0  # batch 1 first, batch 3 last


def test_passages_are_embedded_as_documents_at_the_requested_size():
    client = fake_client()

    embed_documents(
        client, ["a"], model="m", dimensions=DIMENSIONS, tokens_per_minute=None
    )

    config = client.models.calls[0][1]
    assert config.task_type == "RETRIEVAL_DOCUMENT"
    assert config.output_dimensionality == DIMENSIONS


@pytest.mark.parametrize(
    "client_kwargs", [{"drop_last": True}, {"size": DIMENSIONS + 1}]
)
def test_a_short_or_wrong_sized_answer_stops_the_run(client_kwargs):
    with pytest.raises(ValueError, match="Expected"):
        embed_documents(
            fake_client(**client_kwargs),
            ["a", "b"],
            model="m",
            dimensions=DIMENSIONS,
            tokens_per_minute=None,
        )


def text_of_tokens(tokens: int) -> str:
    return "x" * (tokens * CHARS_PER_TOKEN)


def test_batches_respect_both_the_count_and_the_token_budget():
    texts = [text_of_tokens(400)] * 10

    groups = batches(texts, max_texts=4, max_tokens=1000)

    assert [len(group) for group in groups] == [
        2,
        2,
        2,
        2,
        2,
    ]  # 3 x 400 would exceed 1000
    assert [len(group) for group in batches(texts, max_texts=4, max_tokens=10**6)] == [
        4,
        4,
        2,
    ]


def test_a_text_bigger_than_the_budget_gets_a_batch_of_its_own():
    assert [
        len(g) for g in batches([text_of_tokens(50), text_of_tokens(5000)], 100, 1000)
    ] == [1, 1]


def test_pacing_waits_in_proportion_to_tokens_sent():
    waits: list[float] = []
    texts = [
        text_of_tokens(500)
    ] * 4  # 2,000 tokens; budget 1,000 per batch at 2,000/min

    embed_documents(
        fake_client(),
        texts,
        model="m",
        dimensions=DIMENSIONS,
        tokens_per_minute=2000,
        sleep=waits.append,
    )

    assert waits == [30.0, 30.0]  # each 1,000-token batch is half a minute's allowance


def test_no_pacing_when_unlimited():
    waits: list[float] = []

    embed_documents(
        fake_client(),
        ["a"],
        model="m",
        dimensions=DIMENSIONS,
        tokens_per_minute=None,
        sleep=waits.append,
    )

    assert waits == []
