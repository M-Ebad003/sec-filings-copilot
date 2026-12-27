import uuid
from datetime import date
from types import SimpleNamespace

import pytest

from app.retrieval import retriever
from app.retrieval.types import ChunkRef, SearchFilters

DOC_A = uuid.uuid4()
DOC_B = uuid.uuid4()
VECTOR = [0.5, 0.5]


def ref(document_id: uuid.UUID, index: int) -> ChunkRef:
    return ChunkRef(
        id=uuid.uuid5(document_id, str(index)),
        document_id=document_id,
        chunk_index=index,
    )


def row(document_id: uuid.UUID, index: int) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid5(document_id, str(index)),
        document_id=document_id,
        chunk_index=index,
        text=f"chunk {index}",
        page="21",
        section="Item 7. MD&A",
        ticker="AAPL",
        company_name="Apple Inc.",
        form="10-K",
        fiscal_year=2024,
        filing_date=date(2024, 11, 1),
        accession_number="0000320193-24-000123",
    )


class FakeSearch:
    """Stands in for the database and Gemini; records what the retriever asked for."""

    def __init__(self, semantic, keyword, chunks):
        self.semantic, self.keyword, self.chunks = semantic, keyword, chunks
        self.calls: dict[str, object] = {}

    def embed(self, client, question):
        self.calls["embed"] = question
        return VECTOR

    def semantic_search(self, session, vector, *, limit, filters):
        self.calls["semantic"] = (vector, limit, filters)
        return self.semantic

    def keyword_search(self, session, question, *, limit, filters):
        self.calls["keyword"] = (question, limit, filters)
        return self.keyword

    def load_chunks(self, session, keys):
        self.calls["load"] = keys
        return {key: row(*key) for key in keys if key in self.chunks}


@pytest.fixture
def fake(monkeypatch):
    def install(semantic, keyword, chunks):
        search = FakeSearch(semantic, keyword, chunks)
        monkeypatch.setattr(retriever, "embed_query", search.embed)
        monkeypatch.setattr(retriever, "semantic_search", search.semantic_search)
        monkeypatch.setattr(retriever, "keyword_search", search.keyword_search)
        monkeypatch.setattr(retriever, "load_chunks", search.load_chunks)
        return search

    return install


def search(question="How did Services revenue change?", **kwargs):
    return retriever.search_filings(None, None, question, **kwargs)


def test_passages_come_back_in_fused_order_with_scores(fake):
    chunks = {(DOC_A, i) for i in range(10)}
    fake([ref(DOC_A, 5), ref(DOC_A, 2)], [ref(DOC_A, 2)], chunks)

    passages = search(neighbor_radius=0)

    assert [p.chunk_index for p in passages] == [2, 5]
    assert passages[0].score == pytest.approx(1 / 62 + 1 / 61)
    assert passages[0].ticker == "AAPL" and passages[0].page == "21"


def test_each_hit_gets_the_chunks_before_and_after_it(fake):
    chunks = {(DOC_A, i) for i in range(10)}
    fake([ref(DOC_A, 5)], [], chunks)

    [passage] = search()

    assert [n.chunk_index for n in passage.neighbors] == [4, 6]
    assert all(n.score == 0.0 for n in passage.neighbors)


def test_a_chunk_is_shown_once_even_when_hits_are_next_to_each_other(fake):
    chunks = {(DOC_A, i) for i in range(10)}
    fake([ref(DOC_A, 5), ref(DOC_A, 6), ref(DOC_A, 8)], [], chunks)

    first, second, third = search()

    assert [n.chunk_index for n in first.neighbors] == [4]  # 6 is a hit itself
    assert [n.chunk_index for n in second.neighbors] == [7]
    assert [n.chunk_index for n in third.neighbors] == [9]  # 7 already shown


def test_neighbours_stay_inside_the_same_filing_and_its_bounds(fake):
    chunks = {(DOC_A, 0), (DOC_A, 1), (DOC_B, 0)}
    fake([ref(DOC_A, 0)], [], chunks)

    [passage] = search()

    assert [(n.document_id, n.chunk_index) for n in passage.neighbors] == [(DOC_A, 1)]


def test_neighbour_keys_are_loaded_in_one_call_without_negative_indexes(fake):
    search_fake = fake([ref(DOC_A, 0), ref(DOC_B, 4)], [], set())

    search()

    assert search_fake.calls["load"] == {
        (DOC_A, 0),
        (DOC_A, 1),
        (DOC_B, 3),
        (DOC_B, 4),
        (DOC_B, 5),
    }


def test_top_k_limits_the_fused_hits(fake):
    chunks = {(DOC_A, i) for i in range(30)}
    fake([ref(DOC_A, i) for i in range(0, 30, 3)], [], chunks)

    assert len(search(top_k=3)) == 3


def test_question_and_filters_reach_both_searches(fake):
    search_fake = fake([], [], set())
    filters = SearchFilters(ticker="AAPL", fiscal_years=(2024,))

    search("  Services margin  ", filters=filters, candidate_k=20)

    assert search_fake.calls["embed"] == "Services margin"
    assert search_fake.calls["semantic"] == (VECTOR, 20, filters)
    assert search_fake.calls["keyword"] == ("Services margin", 20, filters)


def test_no_hits_returns_nothing_without_loading_chunks(fake):
    search_fake = fake([], [], set())

    assert search() == []
    assert "load" not in search_fake.calls


def test_a_hit_deleted_before_loading_is_skipped(fake):
    fake([ref(DOC_A, 5), ref(DOC_A, 8)], [], {(DOC_A, 8)})

    assert [p.chunk_index for p in search(neighbor_radius=0)] == [8]


def test_a_blank_question_skips_gemini_and_the_database(fake):
    search_fake = fake([ref(DOC_A, 1)], [], set())

    assert search("   ") == []
    assert search_fake.calls == {}
