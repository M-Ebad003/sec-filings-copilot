from postgrest.types import ReturnMethod

from app.auth.dependencies import CurrentUser
from app.database.supabase import get_service_role_client


async def ensure_user(user: CurrentUser) -> None:
    """Make sure the `users` row exists, since threads reference it.

    Uses the service-role client because RLS gives users no INSERT on `users`.
    """
    client = await get_service_role_client()
    await (
        client.table("users")
        .upsert(
            {"id": str(user.id), "email": user.email}, returning=ReturnMethod.minimal
        )
        .execute()
    )
