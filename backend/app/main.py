"""FastAPI application factory."""

from uuid import uuid4

from fastapi import FastAPI

from app.errors import ApiError, api_error_handler
from app.routers import auth as auth_router
from app.routers import logs as logs_router
from app.schemas.api import ChatRequest, ChatResponse, ChatSource, ChatDraft

app = FastAPI(title="Asisten Dokumen Kantor API")
app.add_exception_handler(ApiError, api_error_handler)

app.include_router(auth_router.router)
app.include_router(logs_router.router)



@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "version": "0.1.0-foundation"}


@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    STUB: Fake chat endpoint for foundation testing.
    This bypasses LangGraph and returns a hardcoded mock matching docs/MESSAGE_CONTRACTS.md.
    """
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
