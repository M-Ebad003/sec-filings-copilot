"""The structured answer the agent must return. Field descriptions are sent to the model."""

import uuid

from pydantic import BaseModel, Field


class Citation(BaseModel):
    index: int = Field(ge=1, description="The n in the [n] marker this backs up")
    chunk_id: uuid.UUID = Field(description="The id of the passage being cited")
    quote: str = Field(
        description="Text copied exactly from that passage that supports the claim"
    )


class GroundedAnswer(BaseModel):
    answer: str = Field(description="The answer, with [n] markers after cited claims")
    citations: list[Citation] = Field(
        default_factory=list, description="One entry per [n] marker in the answer"
    )
    insufficient_evidence: bool = Field(
        default=False,
        description="True when the passages found don't fully answer the question",
    )
