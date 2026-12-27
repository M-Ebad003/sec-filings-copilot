import io
import re
from pathlib import Path

import pytest
from alembic.config import Config

from alembic import command
from app.database.base import Base

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def upgrade_sql() -> str:
    # --sql mode prints the statements without connecting to a database.
    output = io.StringIO()
    command.upgrade(Config(ALEMBIC_INI, output_buffer=output), "head", sql=True)
    return output.getvalue()


SQL = upgrade_sql()


def create_table_sql(name: str) -> str:
    match = re.search(rf"CREATE TABLE {name} \((.*?)\n\);", SQL, re.DOTALL)
    assert match, f"migration never creates {name}"
    return match.group(1)


@pytest.mark.parametrize("table", Base.metadata.sorted_tables, ids=lambda t: t.name)
def test_migration_matches_model(table):
    ddl = create_table_sql(table.name)

    for column in table.columns:
        assert re.search(rf"^\s+{column.name} ", ddl, re.MULTILINE), column.name
    for constraint in table.constraints:
        assert f"CONSTRAINT {constraint.name} " in ddl, constraint.name
    for index in table.indexes:
        assert f"CREATE INDEX {index.name} ON {table.name}" in SQL, index.name


@pytest.mark.parametrize("table", Base.metadata.sorted_tables, ids=lambda t: t.name)
def test_every_table_has_row_level_security(table):
    assert f"ALTER TABLE {table.name} ENABLE ROW LEVEL SECURITY" in SQL


def test_only_signed_in_users_can_call_append_chat_turn():
    function = "FUNCTION public.append_chat_turn"
    assert f"CREATE {function}" in SQL
    assert "SECURITY INVOKER" in SQL
    assert re.search(rf"REVOKE EXECUTE ON {function}\(.*\) FROM PUBLIC, anon;", SQL)
    assert re.search(rf"GRANT EXECUTE ON {function}\(.*\) TO authenticated;", SQL)
