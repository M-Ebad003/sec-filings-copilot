from types import SimpleNamespace

import pytest

from app.config import settings
from app.retrieval.embeddings import embed_query


class FakeModels:
    def __init__(self, size: int):
        self.size = size
        self.calls = []

    def embed_content(self, *, model, contents, config):
        self.calls.append((model, contents, config))
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * self.size)])


def test_questions_are_embedded_as_queries_at_the_stored_size():
    models = FakeModels(settings.embedding_dimensions)

    vector = embed_query(SimpleNamespace(models=models), "Services margin")

    [(model, contents, config)] = models.calls
    assert model == settings.embedding_model
    assert contents == "Services margin"
    assert config.task_type == "RETRIEVAL_QUERY"
    assert config.output_dimensionality == settings.embedding_dimensions
    assert len(vector) == settings.embedding_dimensions


def test_a_wrong_sized_vector_is_rejected():
    client = SimpleNamespace(models=FakeModels(size=3))

    with pytest.raises(ValueError, match="query embedding"):
        embed_query(client, "Services margin")
