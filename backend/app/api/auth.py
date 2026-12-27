from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth.dependencies import CurrentUser, get_current_user

router = APIRouter(tags=["auth"])


@router.get("/me")
async def me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict[str, str]:
    """Who the backend thinks you are. The frontend uses it to confirm login works end to end."""
    return {"id": str(user.id), "email": user.email}
