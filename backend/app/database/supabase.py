"""Supabase clients: a shared admin client that skips RLS, and per-user clients that obey it."""

import httpx
from supabase import AsyncClient, AsyncClientOptions, acreate_client

from app.config import settings

SUPABASE_TIMEOUT_SECONDS = 10

# One connection pool for every client, so requests reuse open connections.
# Tokens are not stored on it: each Supabase client sends its own on every request.
_http_client = httpx.AsyncClient(timeout=SUPABASE_TIMEOUT_SECONDS)
_service_role_client: AsyncClient | None = None
_anon_client: AsyncClient | None = None


def _server_options(access_token: str | None = None) -> AsyncClientOptions:
    headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
    # The server never signs in itself, so there is no session to refresh or save.
    return AsyncClientOptions(
        headers=headers,
        auto_refresh_token=False,
        persist_session=False,
        httpx_client=_http_client,
    )


async def get_service_role_client() -> AsyncClient:
    """Shared client that bypasses RLS. Backend only: always filter by user yourself."""
    global _service_role_client

    if _service_role_client is None:
        _service_role_client = await acreate_client(
            settings.supabase_url,
            settings.supabase_service_role_key.get_secret_value(),
            options=_server_options(),
        )

    return _service_role_client


async def get_anon_client() -> AsyncClient:
    """Shared client with no user and no admin rights, used to check login tokens."""
    global _anon_client

    if _anon_client is None:
        _anon_client = await acreate_client(
            settings.supabase_url, settings.supabase_anon_key, options=_server_options()
        )

    return _anon_client


async def create_user_client(access_token: str) -> AsyncClient:
    """Client for one request, acting as the signed-in user, so RLS policies apply."""
    return await acreate_client(
        settings.supabase_url,
        settings.supabase_anon_key,
        options=_server_options(access_token),
    )
