"""Pydantic schemas for agent envelope. Follows docs/MESSAGE_CONTRACTS.md exactly."""

from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


AgentName = Literal["coordinator", "reader", "search", "action", "checker"]
Status = Literal["success", "error"]
ErrorCode = Literal[
    "VALIDATION_ERROR",
    "UNAUTHORIZED",
    "FORBIDDEN",
    "NOT_FOUND",
    "RATE_LIMITED",
    "AGENT_STEP_LIMIT",
    "PROVIDER_ERROR",
    "INTERNAL_ERROR",
]


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    cost_usd: float = 0.0


PayloadT = TypeVar("PayloadT")


class Envelope(BaseModel, Generic[PayloadT]):
    """Base schema (Proposal) from docs/MESSAGE_CONTRACTS.md."""

    model_config = ConfigDict(extra="forbid")

    agent: AgentName
    task_id: UUID
    status: Status
    payload: PayloadT
    metadata: Metadata


class ErrorPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error_code: ErrorCode
    error: str
    retryable: bool


class ErrorEnvelope(BaseModel):
    """Error message schema (Proposal enum; docs/API.md)."""

    model_config = ConfigDict(extra="forbid")

    agent: AgentName
    task_id: UUID
    status: Literal["error"]
    payload: ErrorPayload
    metadata: Metadata
