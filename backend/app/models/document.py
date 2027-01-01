"""documents, document_chunks and extracted_fields models (docs/DATABASE.md)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# Column names stay exactly as in docs/DATABASE.md; the Python attribute
# for documents.metadata is named doc_metadata because "metadata" is reserved.
DOCUMENT_COLUMNS = {
    "file_type": ("pdf", "scan", "photo"),
    "category": ("letter", "invoice", "contract", "policy", "minutes"),
    "language": ("id", "en"),
    "status": ("queued", "processing", "parsed", "error"),
}


def _in_clause(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(_in_clause("file_type", DOCUMENT_COLUMNS["file_type"]), name="file_type"),
        CheckConstraint(_in_clause("category", DOCUMENT_COLUMNS["category"]), name="category"),
        CheckConstraint(_in_clause("language", DOCUMENT_COLUMNS["language"]), name="language"),
        CheckConstraint(_in_clause("status", DOCUMENT_COLUMNS["status"]), name="status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    file_type: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=text("now()"),
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    # Column name in the database stays "metadata" (docs/DATABASE.md).
    doc_metadata: Mapped[dict | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint("chunk_index >= 0", name="chunk_index_positive"),
        CheckConstraint("page IS NULL OR page > 0", name="page_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(768), nullable=False)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_snippet: Mapped[str] = mapped_column(Text, nullable=False)


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id"),
        nullable=False,
    )
    field_name: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
