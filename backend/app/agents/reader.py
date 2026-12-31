"""Reader agent stub."""

from uuid import UUID
from app.schemas.envelope import Envelope, Metadata
from app.schemas.contracts import ReaderOutputPayload, InvoiceFields

def reader_stub(task_id: UUID, doc_id: str) -> Envelope[ReaderOutputPayload]:
    """STUB: Not implemented. Returns fake success payload."""
    return Envelope(
        agent="reader",
        task_id=task_id,
        status="success",
        payload=ReaderOutputPayload(
            document_id=doc_id,
            document_type="invoice",
            fields=InvoiceFields(vendor="STUB Vendor"),
            confidence=0.99
        ),
        metadata=Metadata(step=2)
    )
