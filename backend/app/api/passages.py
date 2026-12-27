import uuid

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import UserClient
from app.database.passages import get_passage
from app.schemas.passages import PassageResponse

router = APIRouter(prefix="/passages", tags=["passages"])


@router.get("/{chunk_id}")
async def get_passage_route(chunk_id: uuid.UUID, client: UserClient) -> PassageResponse:
    """The full filing passage behind a citation. Filings are shared, so any login may read."""
    passage = await get_passage(client, chunk_id)
    if passage is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Passage not found"
        )
    return passage
