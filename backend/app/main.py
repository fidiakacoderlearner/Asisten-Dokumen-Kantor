"""FastAPI application factory."""

from uuid import uuid4

from fastapi import FastAPI

from app.errors import ApiError, api_error_handler
from app.routers import auth as auth_router
from app.routers import logs as logs_router
from app.routers import chat as chat_router
from app.routers import documents as documents_router
from app.schemas.api import ChatRequest, ChatResponse, ChatSource, ChatDraft

app = FastAPI(title="Asisten Dokumen Kantor API")
app.add_exception_handler(ApiError, api_error_handler)

app.include_router(auth_router.router)
app.include_router(logs_router.router)
app.include_router(chat_router.router)
app.include_router(documents_router.router)


@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "version": "0.1.0-foundation"}
