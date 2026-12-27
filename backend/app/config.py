from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Every field is required, so a missing env var stops the app at startup."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: SecretStr

    database_url: SecretStr

    gemini_api_key: SecretStr
    # Chunks and questions must be embedded by the same model, at the same size.
    embedding_model: str
    embedding_dimensions: int
    # Gemini model that writes the answers (same API key as embeddings).
    chat_model: str

    # Comma-separated in the env; read it through `cors_origins`.
    allowed_origins: str

    @property
    def sqlalchemy_database_url(self) -> URL:
        # psycopg 3 is the installed driver; a bare postgresql:// would look for psycopg2.
        # A URL object also hides the password when printed or logged.
        url = make_url(self.database_url.get_secret_value())
        return url.set(drivername="postgresql+psycopg")

    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
