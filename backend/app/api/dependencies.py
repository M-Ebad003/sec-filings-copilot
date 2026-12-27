"""Dependencies shared by the routers: who is calling, and a database client acting as them."""

from typing import Annotated

from fastapi import Depends
from supabase import AsyncClient

from app.auth.dependencies import CurrentUser, get_access_token, get_current_user
from app.database.supabase import create_user_client


async def get_user_client(
    _user: Annotated[CurrentUser, Depends(get_current_user)],
    access_token: Annotated[str, Depends(get_access_token)],
) -> AsyncClient:
    # Depends on get_current_user so the token is verified before any query runs.
    return await create_user_client(access_token)


User = Annotated[CurrentUser, Depends(get_current_user)]
UserClient = Annotated[AsyncClient, Depends(get_user_client)]
