"""Coordinator agent stub."""

from uuid import UUID
from app.schemas.envelope import Envelope, Metadata
from app.schemas.contracts import CoordinatorFinalPayload

def coordinator_stub(task_id: UUID, thread_id: str) -> Envelope[CoordinatorFinalPayload]:
    """STUB: Not implemented. Returns fake success payload."""
    return Envelope(
        agent="coordinator",
        task_id=task_id,
        status="success",
        payload=CoordinatorFinalPayload(
            thread_id=thread_id,
            message_id=str(task_id),
            answer="STUB: Jawaban koordinator palsu.",
            sources=[],
            drafts=[]
        ),
        metadata=Metadata(step=9)
    )
