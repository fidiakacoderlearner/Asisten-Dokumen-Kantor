"""Checker agent implementation."""

import logging
from dataclasses import dataclass
from typing import Callable, Mapping, Optional, Union
from uuid import UUID

from app.agents.checker_rules import verify_checker_rules
from app.schemas.contracts import CheckerOutputPayload, CheckerRequestPayload
from app.schemas.envelope import Envelope, ErrorEnvelope, ErrorPayload, Metadata

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class CheckerContext:
    page_texts: Mapping[str, Mapping[int, str]]
    payment_total: int
    amount_for_limit: int
    contract_limit: Optional[int]
    subtotal: Optional[int] = None
    tax: Optional[int] = None

ContextProvider = Callable[[UUID, CheckerRequestPayload], Optional[CheckerContext]]

def create_checker_agent(
    context_provider: ContextProvider,
) -> Callable[[UUID, CheckerRequestPayload], Union[Envelope[CheckerOutputPayload], ErrorEnvelope]]:
    """
    Checker agent and its provider are created per-request with document context bound in a closure.
    """
    def checker_agent(
        task_id: UUID,
        req: CheckerRequestPayload,
    ) -> Union[Envelope[CheckerOutputPayload], ErrorEnvelope]:
        try:
            ctx = context_provider(task_id, req)
            if not isinstance(ctx, CheckerContext):
                raise ValueError("Context missing or invalid")

            result = verify_checker_rules(
                draft=req.draft,
                sources=req.sources,
                code_calculations=req.code_calculations,
                page_texts=ctx.page_texts,
                payment_total=ctx.payment_total,
                amount_for_limit=ctx.amount_for_limit,
                contract_limit=ctx.contract_limit,
                subtotal=ctx.subtotal,
                tax=ctx.tax,
            )

            return Envelope(
                agent="checker",
                task_id=task_id,
                status="success",
                payload=result,
                metadata=Metadata(step=8)
            )

        except Exception as e:
            logger.error("Checker failed. task_id=%s, error_type=%s", task_id, type(e).__name__)
            return ErrorEnvelope(
                agent="checker",
                task_id=task_id,
                status="error",
                payload=ErrorPayload(
                    error_code="INTERNAL_ERROR",
                    error="Checker failed.",
                    retryable=False
                ),
                metadata=Metadata(step=8)
            )

    return checker_agent
