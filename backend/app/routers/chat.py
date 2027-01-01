"""FastAPI router for POST /api/v1/chat — requires valid JWT token."""
from uuid import uuid4

from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.models.user import User
from app.schemas.api import ChatRequest, ChatResponse, ChatSource, ChatDraft

router = APIRouter()


@router.post("/api/v1/chat")
async def chat(request: ChatRequest, current_user: User = Depends(get_current_user)):
    """Stub: returns hardcoded mock matching docs/MESSAGE_CONTRACTS.md."""
    thread_id = request.thread_id or uuid4()
    return ChatResponse(
        thread_id=thread_id,
        message_id=uuid4(),
        answer="STUB: Ini adalah jawaban palsu (fake) untuk pengujian pondasi (foundation).",
        sources=[
            ChatSource(
                document_id=uuid4(),
                file="stub-invoice.pdf",
                page=1,
                snippet="STUB: Snippet palsu dari dokumen."
            )
        ],
        drafts=[
            ChatDraft(
                draft_id=uuid4(),
                draft_type="email",
                department="finance",
                preview="STUB: Preview email palsu",
                content="STUB: Isi email palsu.",
                status="pending",
                requires_confirmation=True
            )
        ]
    )