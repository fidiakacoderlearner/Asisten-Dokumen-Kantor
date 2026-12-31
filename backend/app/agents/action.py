"""Action agent stub."""

from uuid import UUID
from app.schemas.envelope import Envelope, Metadata
from app.schemas.contracts import ActionOutputPayload

def action_stub(task_id: UUID) -> Envelope[ActionOutputPayload]:
    """STUB: Not implemented. Returns fake success payload."""
    return Envelope(
        agent="action",
        task_id=task_id,
        status="success",
        payload=ActionOutputPayload(
            draft_id="stub-draft-id",
            draft_type="email",
            department="finance",
            recipient="stub@example.com",
            preview="STUB Preview",
            content="STUB Content",
            status="pending",
            requires_confirmation=True
        ),
        metadata=Metadata(step=6)
    )
