import pytest
from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

from app.database.base import Base
from app.database.models import ChatMessage, DocumentChunk

TABLES = Base.metadata.tables


def ddl(element) -> str:
    return str(element.compile(dialect=postgresql.dialect()))


def test_all_tables_are_registered():
    assert set(TABLES) == {
        "users",
        "chat_threads",
        "chat_messages",
        "message_citations",
        "source_documents",
        "document_chunks",
    }


@pytest.mark.parametrize("name", TABLES)
def test_every_foreign_key_is_indexed(name):
    table = TABLES[name]
    leading_columns = {next(iter(index.columns)).name for index in table.indexes} | {
        next(iter(constraint.columns)).name
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert {fk.parent.name for fk in table.foreign_keys} <= leading_columns


def test_message_role_check_uses_wire_values():
    assert "CHECK (role IN ('user', 'assistant', 'system'))" in ddl(
        CreateTable(ChatMessage.__table__)
    )


def test_chunks_support_semantic_and_full_text_search():
    table = DocumentChunk.__table__
    table_ddl = ddl(CreateTable(table))
    index_ddl = " ".join(ddl(CreateIndex(index)) for index in table.indexes)

    assert "embedding VECTOR(1536)" in table_ddl
    assert "GENERATED ALWAYS AS (to_tsvector('english', text)) STORED" in table_ddl
    assert "USING hnsw (embedding vector_cosine_ops)" in index_ddl
    assert "USING gin (search_vector)" in index_ddl


def test_relationships_resolve():
    configure_mappers()
