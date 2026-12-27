import uuid
from types import SimpleNamespace

from sqlalchemy.dialects import postgresql

from app.retrieval import queries
from app.retrieval.types import SearchFilters

VECTOR = [0.1, 0.2, 0.3]
DOC_ID = uuid.uuid4()


def sql(statement) -> str:
    return str(statement.compile(dialect=postgresql.psycopg.dialect()))


def params(statement) -> dict:
    return statement.compile(dialect=postgresql.psycopg.dialect()).params


class FakeSession:
    """Records executed statements; answers each with the next canned result."""

    def __init__(self, *results):
        self.executed = []
        self.results = list(results)

    def execute(self, statement):
        self.executed.append(statement)
        return self.results.pop(0) if self.results else []


def test_semantic_search_orders_by_cosine_distance_and_limits():
    statement = queries.semantic_search_statement(VECTOR, limit=50, filters=None)
    text = sql(statement)

    assert "document_chunks.embedding <=> " in text
    assert "ORDER BY document_chunks.embedding <=>" in text
    assert "document_chunks.embedding IS NOT NULL" in text
    assert "LIMIT" in text
    assert "source_documents.ticker" not in text


def test_filters_add_ticker_year_and_form_conditions():
    filters = SearchFilters(ticker="AAPL", fiscal_years=(2023, 2024), form="10-K")
    statement = queries.semantic_search_statement(VECTOR, limit=5, filters=filters)
    text = sql(statement)

    assert "source_documents.ticker = " in text
    assert "source_documents.fiscal_year IN " in text
    assert "source_documents.form = " in text
    values = list(params(statement).values())
    assert "AAPL" in values and "10-K" in values and [2023, 2024] in values


def test_unset_filter_fields_add_nothing():
    statement = queries.keyword_search_statement(
        "margin", limit=5, filters=SearchFilters()
    )

    assert "WHERE document_chunks.search_vector @@" in sql(statement)
    assert " AND " not in sql(statement)


def test_keyword_search_matches_any_word_and_ranks_by_ts_rank():
    statement = queries.keyword_search_statement(
        "Services gross margin", limit=50, filters=None
    )
    text = sql(statement)

    assert "document_chunks.search_vector @@ CAST(replace(CAST(plainto_tsquery(" in text
    assert "AS TSQUERY)" in text
    assert "ORDER BY ts_rank(document_chunks.search_vector" in text
    assert "DESC" in text
    values = params(statement).values()
    assert "Services gross margin" in values
    assert "english" in values
    assert "&" in values and "|" in values


def test_semantic_search_raises_ef_search_in_the_same_transaction_first():
    hit = (uuid.uuid4(), DOC_ID, 3)
    session = FakeSession([], [hit])

    refs = queries.semantic_search(session, VECTOR, limit=80)

    settings_sql = sql(session.executed[0])
    assert "set_config" in settings_sql
    assert {"hnsw.ef_search", "80", "hnsw.iterative_scan", "strict_order"} <= set(
        params(session.executed[0]).values()
    )
    assert [(r.id, r.document_id, r.chunk_index) for r in refs] == [hit]


def test_small_limits_keep_pgvectors_default_ef_search():
    session = FakeSession([], [])

    queries.semantic_search(session, VECTOR, limit=5)

    assert "40" in params(session.executed[0]).values()


def test_load_chunks_fetches_all_keys_in_one_query_with_filing_details():
    keys = {(DOC_ID, 0), (DOC_ID, 1)}
    row = SimpleNamespace(document_id=DOC_ID, chunk_index=1)
    session = FakeSession([row])

    loaded = queries.load_chunks(session, keys)

    assert loaded == {(DOC_ID, 1): row}
    assert len(session.executed) == 1
    text = sql(session.executed[0])
    assert "(document_chunks.document_id, document_chunks.chunk_index) IN" in text
    assert "source_documents.accession_number" in text


def test_load_chunks_skips_the_database_when_there_is_nothing_to_load():
    session = FakeSession()

    assert queries.load_chunks(session, set()) == {}
    assert session.executed == []
