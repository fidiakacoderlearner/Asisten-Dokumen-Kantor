"""Payload schemas for MESSAGE_CONTRACTS.md steps (Proposal, followed exactly)."""

from __future__ import annotations

from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    file: str
    page: int
    snippet: str


# Step 1: User input to Coordinator
class CoordinatorInputPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread_id: str
    message: str
    document_ids: list[str] = Field(default_factory=list)
    intent: str


# Step 2: Coordinator delegates to Reader
class ReaderRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    file_type: Literal["pdf", "scan", "photo"]
    category: Literal["letter", "invoice", "contract", "policy", "minutes"]
    language: Literal["id", "en"]
    extract_fields: list[str]


# Step 3: Reader output
class InvoiceFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vendor: Optional[str] = None
    invoice_number: Optional[str] = None
    date: Optional[str] = None
    total: Optional[int] = None
    currency: Optional[str] = None


class ReaderOutputPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    document_type: str
    fields: InvoiceFields
    confidence: float


# Step 4: Coordinator delegates to Search
class SearchRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    document_id: str
    top_k: int = 5


# Step 5: Search output
class SearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    file: str
    page: int
    snippet: str
    extracted_limit_idr: Optional[int] = None
    approval_threshold_idr: Optional[int] = None


class SearchOutputPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    results: list[SearchResult]


# Step 6: Backend deterministic math + Coordinator delegates to Action
class CodeCalculations(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_total: int
    contract_limit: int
    difference: int
    exceeds_contract: bool
    approval_threshold: int
    approval_required: bool


class ActionRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code_calculations: CodeCalculations
    draft_type: Literal["email", "reminder", "task", "routing"]
    department: Literal["finance", "hr", "legal", "general"]
    recipient: str


# Step 7: Action output
class ActionOutputPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: str
    draft_type: Literal["email", "reminder", "task", "routing"]
    department: Literal["finance", "hr", "legal", "general"]
    recipient: str
    preview: str
    content: str
    status: Literal["pending"]
    requires_confirmation: bool


# Step 8: Coordinator delegates to Checker
class DraftRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: str
    draft_type: Literal["email", "reminder", "task", "routing"]
    content: str


class CheckerRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft: DraftRef
    sources: list[SourceRef]
    code_calculations: CodeCalculations


# Step 9: Checker output
class CheckerOutputPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verified: bool
    citation_ok: bool
    math_ok: bool
    approval_required: bool
    reasoning: str


# Step 10: Coordinator -> User response
class DraftSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: str
    draft_type: Literal["email", "reminder", "task", "routing"]
    department: Literal["finance", "hr", "legal", "general"]
    preview: str
    content: str
    status: Literal["pending"]
    requires_confirmation: bool


class CoordinatorFinalPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread_id: str
    message_id: str
    answer: str
    sources: list[SourceRef]
    drafts: list[DraftSummary]


class CoordinatorFinalMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step: int
    total_latency_ms: int
    total_cost_usd: float
