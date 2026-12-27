"""Direct Postgres connection pool for the shared filing corpus.

Connects as the DATABASE_URL role, which bypasses RLS: use it only for
source_documents / document_chunks. Per-user chat data goes through the
user's Supabase client so RLS still applies.
"""

from sqlalchemy import create_engine

from app.config import settings

# One pool per process. pool_pre_ping replaces connections the network dropped while idle.
engine = create_engine(settings.sqlalchemy_database_url, pool_pre_ping=True)
