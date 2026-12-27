"""Request and response bodies for the chat API. Field names are camelCase on the wire."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import AliasGenerator, BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

MAX_TITLE_LENGTH = 255


class TextPart(BaseModel):
    type: Literal["text"] = "text"
    text: str


class UIMessage(BaseModel):
    """AI SDK v5 `UIMessage`, keeping only text parts for now."""

    id: str
    role: Literal["user", "assistant", "system"]
    parts: list[TextPart]

    @field_validator("parts", mode="before")
    @classmethod
    def drop_unknown_parts(cls, parts: Any) -> Any:
        # The browser also sends parts like {"type": "step-start"}; they carry no text we need.
        if not isinstance(parts, list):
            return parts
        return [
            part
            for part in parts
            if not (isinstance(part, dict) and part.get("type") != "text")
        ]


class CitationResponse(BaseModel):
    """One source behind an answer. Same shape in the live stream and in saved history."""

    model_config = ConfigDict(
        alias_generator=AliasGenerator(serialization_alias=to_camel)
    )

    index: int
    chunk_id: uuid.UUID
    quote: str
    ticker: str
    company_name: str | None
    form: str
    fiscal_year: int | None
    filing_date: date
    page: str | None
    section: str | None


class CitationList(BaseModel):
    citations: list[CitationResponse]


class CitationsPart(BaseModel):
    """AI SDK data part; the UI turns it into source chips and clickable [n] markers."""

    type: Literal["data-citations"] = "data-citations"
    data: CitationList


class HistoryMessage(BaseModel):
    id: str
    role: Literal["user", "assistant", "system"]
    parts: list[TextPart | CitationsPart]


class CreateThreadRequest(BaseModel):
    title: str | None = Field(default=None, max_length=MAX_TITLE_LENGTH)


class ThreadResponse(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")


class ThreadListResponse(BaseModel):
    threads: list[ThreadResponse]


class MessageHistoryResponse(BaseModel):
    messages: list[HistoryMessage]


class StreamRequest(BaseModel):
    thread_id: uuid.UUID = Field(validation_alias="threadId")
    messages: list[UIMessage]
