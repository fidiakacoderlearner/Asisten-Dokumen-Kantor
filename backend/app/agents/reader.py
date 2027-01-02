"""Reader agent for the Coordinator.

Reads previously saved ``extracted_fields`` (no new Gemini call) and returns
``Envelope[ReaderOutputPayload]`` with ``InvoiceFields``.
"""
from __future__ import annotations

import logging
from typing import Callable, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.permissions import parse_idr_total
from app.schemas.contracts import InvoiceFields, ReaderOutputPayload
from app.schemas.envelope import Envelope, ErrorEnvelope, ErrorPayload, Metadata

logger = logging.getLogger(__name__)


def _error(task_id: UUID, code: str, message: str) -> ErrorEnvelope:
    return ErrorEnvelope(
        agent="reader",
        task_id=task_id,
        status="error",
        payload=ErrorPayload(error_code=code, error=message, retryable=False),
        metadata=Metadata(step=2),
    )


def make_reader_fn(
    session_factory: Optional[Callable[[], Session]] = None,
) -> Callable[[UUID, str], Envelope[ReaderOutputPayload] | ErrorEnvelope]:
    """Build a Coordinator-compatible ``reader_fn(task_id, doc_id)``.

    *session_factory* is injectable; when omitted the factory from ``app.db``
    is resolved at call time. ``get_sessionmaker()`` returns a sessionmaker, so
    call it once to obtain the factory and once more to open a Session.
    """

    def reader_fn(task_id: UUID, doc_id: str) -> Envelope[ReaderOutputPayload] | ErrorEnvelope:
        from app.db import get_sessionmaker

        factory = session_factory or get_sessionmaker
        db = factory()
        if not isinstance(db, Session):
            # A factory returning a sessionmaker (e.g. get_sessionmaker itself)
            # needs one more call to actually create a Session.
            db = db()
        try:
            from app.models.document import Document, ExtractedField

            try:
                doc_uuid = UUID(str(doc_id))
            except (ValueError, AttributeError, TypeError):
                return _error(task_id, "NOT_FOUND", "Dokumen tidak ditemukan.")

            doc = db.get(Document, doc_uuid)
            if doc is None:
                return _error(task_id, "NOT_FOUND", "Dokumen tidak ditemukan.")
            if doc.status != "parsed":
                return _error(
                    task_id, "VALIDATION_ERROR", "Dokumen belum selesai diproses."
                )

            rows = db.scalars(
                select(ExtractedField).where(ExtractedField.document_id == doc_uuid)
            ).all()
            fields_dict: dict[str, str] = {row.field_name: row.value for row in rows}

            # Non-IDR invoices: value stays in extracted_fields, payload total is None.
            currency = fields_dict.get("currency")
            parsed_total = None
            if currency == "IDR" and fields_dict.get("total") is not None:
                dec = parse_idr_total(fields_dict["total"])
                # Never round money: only exact integers fit InvoiceFields.total.
                if dec is not None and dec == dec.to_integral_value():
                    parsed_total = int(dec)

            payload = ReaderOutputPayload(
                document_id=str(doc_id),
                document_type=doc.category,
                fields=InvoiceFields(
                    vendor=fields_dict.get("vendor"),
                    invoice_number=fields_dict.get("invoice_number"),
                    date=fields_dict.get("date"),
                    total=parsed_total,
                    currency=currency,
                ),
                confidence=0.99,
            )
            return Envelope(
                agent="reader",
                task_id=task_id,
                status="success",
                payload=payload,
                metadata=Metadata(step=2),
            )
        except Exception:
            logger.exception("Reader agent failed for %s", doc_id)
            return _error(task_id, "INTERNAL_ERROR", "Reader failed.")
        finally:
            db.close()

    return reader_fn


reader_fn = make_reader_fn()
