"""Checker agent stub."""

from uuid import UUID
from app.schemas.envelope import Envelope, Metadata
from app.schemas.contracts import CheckerOutputPayload

def checker_stub(task_id: UUID) -> Envelope[CheckerOutputPayload]:
    """STUB: Not implemented. Returns fake success payload."""
    return Envelope(
        agent="checker",
        task_id=task_id,
        status="success",
        payload=CheckerOutputPayload(
            verified=True,
            citation_ok=True,
            math_ok=True,
            approval_required=False,
            reasoning="STUB: Reasoning palsu."
        ),
        metadata=Metadata(step=8)
    )
