from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.database.models.chat_thread import ChatThread


class User(Base, TimestampMixin):
    """One row per Supabase Auth user (`auth.users.id`)."""

    __tablename__ = "users"

    # No default: the id always comes from Supabase Auth.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320))
    display_name: Mapped[str | None] = mapped_column(String(255))

    chat_threads: Mapped[list[ChatThread]] = relationship(
        back_populates="owner", cascade="all, delete-orphan", passive_deletes=True
    )
