"""Reads single filing passages for the citation panel."""

import uuid

from supabase import AsyncClient

from app.schemas.passages import PassageResponse


async def get_passage(
    client: AsyncClient, chunk_id: uuid.UUID
) -> PassageResponse | None:
    response = await (
        client.table("document_chunks")
        .select("id,text,document:source_documents(source_url)")
        .eq("id", str(chunk_id))
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    row = response.data[0]
    return PassageResponse(
        id=row["id"], text=row["text"], source_url=row["document"]["source_url"]
    )
