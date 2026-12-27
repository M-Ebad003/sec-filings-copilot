import pytest
from pydantic import ValidationError

from app.config import Settings

ENV = {
    "SUPABASE_URL": "https://test.supabase.co",
    "SUPABASE_ANON_KEY": "anon-key",
    "SUPABASE_SERVICE_ROLE_KEY": "service-secret",
    "DATABASE_URL": "postgresql://postgres:db-secret@db.test.supabase.co:5432/postgres",
    "GEMINI_API_KEY": "gemini-secret",
    "EMBEDDING_MODEL": "gemini-embedding-001",
    "EMBEDDING_DIMENSIONS": "1536",
    "CHAT_MODEL": "gemini-3.8-flash",
    "ALLOWED_ORIGINS": "http://localhost:5173",
}


@pytest.fixture(autouse=True)
def env(monkeypatch):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)


def load_settings() -> Settings:
    return Settings(_env_file=None)


@pytest.mark.parametrize("name", ENV)
def test_missing_variable_fails_without_leaking_secrets(monkeypatch, name):
    monkeypatch.delenv(name)

    with pytest.raises(ValidationError) as error:
        load_settings()

    assert name.lower() in str(error.value)
    assert "secret" not in str(error.value)


def test_repr_hides_secrets():
    assert "secret" not in repr(load_settings())


def test_cors_origins_splits_and_trims(monkeypatch):
    monkeypatch.setenv(
        "ALLOWED_ORIGINS", "http://localhost:5173, https://app.example.com,"
    )

    assert load_settings().cors_origins == [
        "http://localhost:5173",
        "https://app.example.com",
    ]


def test_sqlalchemy_url_uses_psycopg3_and_hides_password():
    url = load_settings().sqlalchemy_database_url

    assert url.drivername == "postgresql+psycopg"
    assert url.host == "db.test.supabase.co"
    assert "secret" not in str(url)
