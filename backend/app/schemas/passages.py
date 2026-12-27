import uuid

from pydantic import BaseModel, Field


class PassageResponse(BaseModel):
    id: uuid.UUID
    text: str
    source_url: str = Field(serialization_alias="sourceUrl")
