"""API request/response schemas. Follows docs/API.md (Proposal)."""

from __future__ import annotations

from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


Role = Literal["admin", "finance_manager", "employee"]
Category = Literal["letter", "invoice", "contract", "policy", "minutes"]
Language = Literal["id", "en"]
DocStatus = Literal["queued", "processing", "parsed", "error"]
DraftType = Literal["email", "reminder", "task", "routing"]
Department = Literal["finance", "hr", "legal", "general"]
Decision = Literal["approve", "reject"]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str
    password: str


class LoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    role: Role


class UploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    status: Literal["queued"]


class ExtractedField(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_name: str
    value: str
    source_page: Optional[int] = None


class DocumentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    filename: str
    file_type: Literal["pdf", "scan", "photo"]
    category: Category
    language: Language
    status: DocStatus
    extracted_fields: list[ExtractedField] = Field(default_factory=list)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread_id: Optional[UUID] = None
    message: str
    document_ids: list[UUID] = Field(default_factory=list)


class ChatSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    file: str
    page: int
    snippet: str


class ChatDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: UUID
    draft_type: DraftType
    department: Department
    preview: str
    content: str
    status: Literal["pending"]
    requires_confirmation: bool


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread_id: UUID
    message_id: UUID
    answer: str
    sources: list[ChatSource]
    drafts: list[ChatDraft]


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    note: Optional[str] = None


class ConfirmResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: UUID
    status: Literal["approved", "rejected"]


class ApiError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error_code: str
    error: str
    retryable: bool
    message_id: Optional[UUID] = None
