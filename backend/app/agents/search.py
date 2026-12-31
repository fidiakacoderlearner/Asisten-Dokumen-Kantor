"""Search agent stub."""

from uuid import UUID
from app.schemas.envelope import Envelope, Metadata
from app.schemas.contracts import SearchOutputPayload

def search_stub(task_id: UUID) -> Envelope[SearchOutputPayload]:
    """STUB: Not implemented. Returns fake success payload."""
    return Envelope(
        agent="search",
        task_id=task_id,
        status="success",
        payload=SearchOutputPayload(results=[]),
        metadata=Metadata(step=4)
    )
