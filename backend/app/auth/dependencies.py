"""FastAPI dependencies that turn a Supabase login token into the current user."""

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase_auth.errors import AuthApiError, AuthRetryableError

from app.database.supabase import get_anon_client

# auto_error=False so every missing or bad token gets the same 401 below.
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class CurrentUser:
    id: uuid.UUID
    email: str


def _unauthorized(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if credentials is None or not credentials.credentials.strip():
        raise _unauthorized()
    return credentials.credentials.strip()


async def get_current_user(
    access_token: Annotated[str, Depends(get_access_token)],
) -> CurrentUser:
    # Supabase checks the signature, the expiry and that the user still exists.
    client = await get_anon_client()
    try:
        response = await client.auth.get_user(jwt=access_token)
    except AuthApiError as error:
        raise _unauthorized("Invalid or expired token") from error
    except AuthRetryableError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not reach the login service",
        ) from error

    if response is None or not response.user.email:
        raise _unauthorized("Invalid or expired token")

    return CurrentUser(id=uuid.UUID(response.user.id), email=response.user.email)
