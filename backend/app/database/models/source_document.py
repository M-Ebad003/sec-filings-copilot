from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKey

if TYPE_CHECKING:
    from app.database.models.document_chunk import DocumentChunk


class SourceDocument(Base, TimestampMixin):
    """One SEC filing, stored as normalized Markdown."""

    __tablename__ = "source_documents"
    __table_args__ = (
        UniqueConstraint(
            "accession_number", name="uq_source_documents_accession_number"
        ),
        CheckConstraint("form IN ('10-K', '10-Q')", name="form_valid"),
        Index("ix_source_documents_ticker_fiscal_year", "ticker", "fiscal_year"),
    )

    id: Mapped[UUIDPrimaryKey]
    ticker: Mapped[str] = mapped_column(String(16))
    cik: Mapped[str] = mapped_column(String(10))
    company_name: Mapped[str | None] = mapped_column(String(255))
    form: Mapped[str] = mapped_column(String(16))
    filing_date: Mapped[date]
    report_date: Mapped[date | None]
    fiscal_year: Mapped[int | None]
    accession_number: Mapped[str] = mapped_column(String(32))
    primary_document: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str]
    markdown_content: Mapped[str | None]
    ingested_at: Mapped[datetime | None]

    chunks: Mapped[list[DocumentChunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )
