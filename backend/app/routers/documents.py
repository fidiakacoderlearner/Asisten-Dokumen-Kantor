"""Document upload and retrieval endpoints (docs/API.md)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.errors import ApiError, forbidden_error, validation_error
from app.models.document import Document, ExtractedField
from app.models.user import User
from app.permissions import can_upload_document, can_view_documents
from app.schemas.api import (
    DocumentResponse,
    ExtractedField as ExtractedFieldSchema,
    UploadResponse,
)
from app.services.pipeline import process_document_pipeline

router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_CATEGORIES = {"letter", "invoice", "contract", "policy", "minutes"}
ALLOWED_LANGUAGES = {"id", "en"}

# Resolve upload folder independently of current working directory.
UPLOAD_DIR = Path(__file__).resolve().parents[2] / "data" / "uploads"


def _extension_for_detected(content_head: bytes, file_type: str) -> str:
    if file_type == "pdf":
        return ".pdf"
    if content_head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content_head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    return ".bin"


def _detect_file_type(content_head: bytes) -> str | None:
    """Return internal file_type based on magic bytes, or None if unsupported."""
    if content_head.startswith(b"%PDF-"):
        return "pdf"
    # JPEG: starts with FF D8 FF
    if len(content_head) >= 3 and content_head.startswith(b"\xff\xd8\xff"):
        return "photo"
    # PNG: 89 50 4E 47 0D 0A 1A 0A
    if content_head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "photo"
    return None


async def _read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read upload in chunks up to max_bytes+1 to enforce size without unlimited memory use.

    Raises ApiError(VALIDATION_ERROR) when too large or empty.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise validation_error("Ukuran file melebihi batas 10 MB.")
        chunks.append(chunk)

    content = b"".join(chunks)
    if not content:
        raise validation_error("File kosong atau tidak valid.")
    return content


# Injectable for tests so BackgroundTasks never touches DATABASE_URL.
PIPELINE_SESSION_FACTORY: Callable[[], Session] | None = None
PROCESS_DOCUMENT_PIPELINE: Callable[..., None] = process_document_pipeline

@router.post("/api/v1/upload", response_model=UploadResponse, status_code=200)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile | None = File(default=None),
    category: str | None = Form(default=None),
    language: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    if not can_upload_document(current_user.role):
        raise forbidden_error("Hanya admin yang dapat mengunggah dokumen.")

    if file is None or category is None or language is None:
        raise validation_error("Field file, category, dan language wajib diisi.")

    if category not in ALLOWED_CATEGORIES:
        raise validation_error("Kategori dokumen tidak valid.")
    if language not in ALLOWED_LANGUAGES:
        raise validation_error("Bahasa dokumen tidak valid.")

    content = await _read_upload_limited(file, MAX_UPLOAD_BYTES)

    detected_type = _detect_file_type(content)
    if detected_type is None:
        raise validation_error("Tipe file tidak didukung. Gunakan PDF, JPG, atau PNG.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    document_id = uuid.uuid4()
    ext = _extension_for_detected(content, detected_type)
    stored_name = f"{document_id}{ext}"
    stored_path = UPLOAD_DIR / stored_name

    try:
        stored_path.write_bytes(content)
    except OSError as exc:
        raise ApiError(
            status_code=500,
            error_code="INTERNAL_ERROR",
            error="Gagal menyimpan file unggahan.",
            retryable=False,
        ) from exc

    original_filename = Path(file.filename or "upload").name or "upload"
    doc = Document(
        id=document_id,
        filename=original_filename,
        file_type=detected_type,
        category=category,
        language=language,
        status="queued",
        uploaded_by=current_user.id,
        file_path=str(stored_path),
        doc_metadata=None,
    )

    try:
        db.add(doc)
        db.commit()
    except Exception as exc:
        db.rollback()
        try:
            if stored_path.exists():
                stored_path.unlink()
        except OSError:
            pass
        if isinstance(exc, ApiError):
            raise
        raise ApiError(
            status_code=500,
            error_code="INTERNAL_ERROR",
            error="Gagal menyimpan data dokumen ke database.",
            retryable=False,
        ) from exc

    background_tasks.add_task(
        PROCESS_DOCUMENT_PIPELINE,
        document_id,
        current_user.id,
        PIPELINE_SESSION_FACTORY,
    )

    return UploadResponse(document_id=document_id, status="queued")



@router.get("/api/v1/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    doc = db.scalar(select(Document).where(Document.id == document_id))
    if doc is None:
        raise ApiError(
            status_code=404,
            error_code="NOT_FOUND",
            error="Dokumen tidak ditemukan.",
            retryable=False,
        )

    if not can_view_documents(current_user.role, doc.category):
        raise forbidden_error("Anda tidak memiliki akses ke dokumen ini.")

    fields = db.scalars(
        select(ExtractedField).where(ExtractedField.document_id == doc.id)
    ).all()

    return DocumentResponse(
        document_id=doc.id,
        filename=doc.filename,
        file_type=doc.file_type,
        category=doc.category,
        language=doc.language,
        status=doc.status,
        extracted_fields=[
            ExtractedFieldSchema(
                field_name=f.field_name,
                value=f.value,
                source_page=f.source_page,
            )
            for f in fields
        ],
    )
