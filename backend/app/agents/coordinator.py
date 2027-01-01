import logging
import operator
from typing import Annotated, Any, Callable, List, Optional, TypedDict, Union
from uuid import UUID, uuid4

from langgraph.graph import END, StateGraph

logger = logging.getLogger(__name__)


def _fmt_money(value: int) -> str:
    return f"{value:,}".replace(",", ".")

from app.schemas.contracts import (
    ActionOutputPayload,
    ActionRequestPayload,
    CheckerOutputPayload,
    CheckerRequestPayload,
    CodeCalculations,
    CoordinatorFinalPayload,
    DraftRef,
    DraftSummary,
    ReaderOutputPayload,
    SearchOutputPayload,
    SourceRef,
)
from app.schemas.envelope import Envelope, ErrorEnvelope, Metadata


def _is_uuid(value: Any) -> bool:
    try:
        UUID(str(value))
        return True
    except (ValueError, AttributeError, TypeError):
        return False


class CoordinatorState(TypedDict):
    thread_id: str
    message: str
    document_ids: List[str]
    invoice_total: Optional[int]
    contract_limit: Optional[int]
    sources: List[SourceRef]
    calculations: Optional[CodeCalculations]
    action_output: Optional[ActionOutputPayload]
    checker_output: Optional[CheckerOutputPayload]
    step_count: Annotated[int, operator.add]
    errors: List[str]
    conflicting_limits: List[int]
    final_output: Optional[CoordinatorFinalPayload]


def _user_error_msg() -> str:
    return "Terjadi kesalahan pada agen."


def create_coordinator_graph(
    reader_fn: Callable[[UUID, str], Union[Envelope[ReaderOutputPayload], ErrorEnvelope]],
    search_fn: Callable[[str, str], Union[Envelope[SearchOutputPayload], ErrorEnvelope]],
    action_fn: Callable[[UUID, ActionRequestPayload], Union[Envelope[ActionOutputPayload], ErrorEnvelope]],
    checker_fn: Callable[[UUID, CheckerRequestPayload], Union[Envelope[CheckerOutputPayload], ErrorEnvelope]],
):
    workflow = StateGraph(CoordinatorState)

    def reader_node(state: CoordinatorState):
        if state["step_count"] >= 10:
            return {}
        for did in state["document_ids"]:
            if not _is_uuid(did):
                return {
                    "errors": [f"Invalid document_id UUID: {did}"],
                    "step_count": 1,
                }
        doc_id = state["document_ids"][0]
        try:
            res = reader_fn(uuid4(), doc_id)
            if res.status == "error":
                logger.error("Reader error envelope: %s", res.payload.error)
                return {
                    "errors": [f"Reader error: {res.payload.error}"],
                    "step_count": 1,
                }
            return {
                "invoice_total": res.payload.fields.total,
                "step_count": 1,
            }
        except Exception:
            logger.exception("Reader agent failed")
            return {"errors": ["Reader exception"], "step_count": 1}

    def search_node(state: CoordinatorState):
        if state["step_count"] >= 10:
            return {}
        doc_id = state["document_ids"][0]
        try:
            res = search_fn("contract limit", doc_id)
            if res.status == "error":
                logger.error("Search error envelope: %s", res.payload.error)
                return {
                    "errors": [f"Search error: {res.payload.error}"],
                    "step_count": 1,
                }
            sources: List[SourceRef] = []
            for r in res.payload.results:
                if not _is_uuid(r.document_id):
                    return {
                        "errors": [f"Invalid source document_id UUID: {r.document_id}"],
                        "step_count": 1,
                    }
                sources.append(
                    SourceRef(
                        document_id=r.document_id,
                        file=r.file,
                        page=r.page,
                        snippet=r.snippet,
                    )
                )
            limits = [r.extracted_limit_idr for r in res.payload.results if r.extracted_limit_idr is not None]
            if not limits:
                return {"sources": sources, "step_count": 1}
            unique_limits = sorted(set(limits))
            if len(unique_limits) > 1:
                return {
                    "sources": sources,
                    "conflicting_limits": unique_limits,
                    "step_count": 1,
                }
            return {
                "contract_limit": unique_limits[0],
                "sources": sources,
                "step_count": 1,
            }
        except Exception:
            logger.exception("Search agent failed")
            return {"errors": ["Search exception"], "step_count": 1}

    def calculation_node(state: CoordinatorState):
        total = state["invoice_total"]
        limit = state["contract_limit"]
        calc = CodeCalculations(
            invoice_total=total,
            contract_limit=limit,
            difference=total - limit,
            exceeds_contract=total > limit,
            approval_threshold=10000000,
            approval_required=total > 10000000,
        )
        return {"calculations": calc}

    def action_node(state: CoordinatorState):
        if state["step_count"] >= 10:
            return {}
        req = ActionRequestPayload(
            code_calculations=state["calculations"],
            draft_type="email",
            department="finance",
            recipient="finance@example.com",
        )
        try:
            res = action_fn(uuid4(), req)
            if res.status == "error":
                logger.error("Action error envelope: %s", res.payload.error)
                return {
                    "errors": [f"Action error: {res.payload.error}"],
                    "step_count": 1,
                }
            ao = res.payload
            if not _is_uuid(ao.draft_id):
                return {
                    "errors": [f"Invalid draft_id UUID: {ao.draft_id}"],
                    "step_count": 1,
                }
            if not ao.requires_confirmation:
                return {
                    "errors": ["Action requires_confirmation must be true"],
                    "step_count": 1,
                }
            return {"action_output": ao, "step_count": 1}
        except Exception:
            logger.exception("Action agent failed")
            return {"errors": ["Action exception"], "step_count": 1}

    def checker_node(state: CoordinatorState):
        if state["step_count"] >= 10:
            return {}
        draft = DraftRef(
            draft_id=state["action_output"].draft_id,
            draft_type=state["action_output"].draft_type,
            content=state["action_output"].content,
        )
        req = CheckerRequestPayload(
            draft=draft,
            sources=state["sources"],
            code_calculations=state["calculations"],
        )
        try:
            res = checker_fn(uuid4(), req)
            if res.status == "error":
                logger.error("Checker error envelope: %s", res.payload.error)
                return {
                    "errors": [f"Checker error: {res.payload.error}"],
                    "step_count": 1,
                }
            return {"checker_output": res.payload, "step_count": 1}
        except Exception:
            logger.exception("Checker agent failed")
            return {"errors": ["Checker exception"], "step_count": 1}

    def final_node(state: CoordinatorState):
        if state["step_count"] >= 10:
            return {}
        calc = state["calculations"]
        answer = ""
        drafts: List[DraftSummary] = []
        if state["checker_output"] is not None and not state["checker_output"].verified:
            answer = "Draf tidak dapat diverifikasi."
        elif state["action_output"] is not None:
            ao = state["action_output"]
            drafts = [
                DraftSummary(
                    draft_id=ao.draft_id,
                    draft_type=ao.draft_type,
                    department=ao.department,
                    preview=ao.preview,
                    content=ao.content,
                    status=ao.status,
                    requires_confirmation=ao.requires_confirmation,
                )
            ]
            if calc is not None:
                total = calc.invoice_total
                limit = calc.contract_limit
                if calc.exceeds_contract:
                    answer = f"Belum bisa. Nilai invoice Rp {_fmt_money(calc.difference)} di atas kontrak."
                    answer += f" Nilai invoice Rp {_fmt_money(total)}, kontrak Rp {_fmt_money(limit)}."
                else:
                    answer = f"Nilai invoice Rp {_fmt_money(total)} masih dalam batas kontrak."
                if calc.approval_required:
                    answer += " Persetujuan manajer keuangan diperlukan."
        final_payload = CoordinatorFinalPayload(
            thread_id=state["thread_id"],
            message_id=str(uuid4()),
            answer=answer,
            sources=state["sources"],
            drafts=drafts,
        )
        return {"final_output": final_payload, "step_count": 1}

    def conflict_node(state: CoordinatorState):
        limits = sorted(state["conflicting_limits"])
        limits_str = " dan ".join([f"Rp {_fmt_money(l)}" for l in limits])
        answer = f"Ditemukan limit kontrak berbeda: {limits_str}. Mohon tentukan mana yang benar."
        final_payload = CoordinatorFinalPayload(
            thread_id=state["thread_id"],
            message_id=str(uuid4()),
            answer=answer,
            sources=state["sources"],
            drafts=[],
        )
        return {"final_output": final_payload, "step_count": 1}

    def empty_search_node(state: CoordinatorState):
        final_payload = CoordinatorFinalPayload(
            thread_id=state["thread_id"],
            message_id=str(uuid4()),
            answer="Saya tidak tahu",
            sources=[],
            drafts=[],
        )
        return {"final_output": final_payload}

    def missing_data_node(state: CoordinatorState):
        missing: List[str] = []
        if state["invoice_total"] is None:
            missing.append("invoice total")
        if state["contract_limit"] is None:
            missing.append("contract limit")
        final_payload = CoordinatorFinalPayload(
            thread_id=state["thread_id"],
            message_id=str(uuid4()),
            answer=f"Data berikut tidak ditemukan: {', '.join(missing)}.",
            sources=state["sources"],
            drafts=[],
        )
        return {"final_output": final_payload}

    def error_node(state: CoordinatorState):
        final_payload = CoordinatorFinalPayload(
            thread_id=state["thread_id"],
            message_id=str(uuid4()),
            answer=_user_error_msg(),
            sources=state.get("sources", []),
            drafts=[],
        )
        return {"final_output": final_payload}

    def step_limit_node(state: CoordinatorState):
        final_payload = CoordinatorFinalPayload(
            thread_id=state["thread_id"],
            message_id=str(uuid4()),
            answer="AGENT_STEP_LIMIT: Batas langkah agen tercapai.",
            sources=state.get("sources", []),
            drafts=[],
        )
        return {"final_output": final_payload}

    def router_reader(state: CoordinatorState):
        if state["errors"]:
            return "error"
        if state["step_count"] >= 10:
            return "step_limit"
        return "search"

    def router_search(state: CoordinatorState):
        if state["errors"]:
            return "error"
        if state["step_count"] >= 10:
            return "step_limit"
        if state.get("conflicting_limits") and len(state["conflicting_limits"]) > 1:
            return "conflict"
        if not state["sources"]:
            return "empty_search"
        if state["invoice_total"] is None or state["contract_limit"] is None:
            return "missing_data"
        return "calculation"

    def router_action(state: CoordinatorState):
        if state["errors"]:
            return "error"
        if state["step_count"] >= 10:
            return "step_limit"
        return "checker"

    def router_checker(state: CoordinatorState):
        if state["errors"]:
            return "error"
        if state["step_count"] >= 10:
            return "step_limit"
        return "final"

    workflow.add_node("reader", reader_node)
    workflow.add_node("search", search_node)
    workflow.add_node("conflict", conflict_node)
    workflow.add_node("calculation", calculation_node)
    workflow.add_node("action", action_node)
    workflow.add_node("checker", checker_node)
    workflow.add_node("final", final_node)
    workflow.add_node("empty_search", empty_search_node)
    workflow.add_node("missing_data", missing_data_node)
    workflow.add_node("error", error_node)
    workflow.add_node("step_limit", step_limit_node)

    workflow.set_entry_point("reader")
    workflow.add_conditional_edges(
        "reader", router_reader, {"search": "search", "error": "error", "step_limit": "step_limit"}
    )
    workflow.add_conditional_edges(
        "search",
        router_search,
        {
            "calculation": "calculation",
            "conflict": "conflict",
            "empty_search": "empty_search",
            "missing_data": "missing_data",
            "error": "error",
            "step_limit": "step_limit",
        },
    )
    workflow.add_edge("calculation", "action")
    workflow.add_conditional_edges(
        "action", router_action, {"checker": "checker", "error": "error", "step_limit": "step_limit"}
    )
    workflow.add_conditional_edges(
        "checker", router_checker, {"final": "final", "error": "error", "step_limit": "step_limit"}
    )
    workflow.add_edge("conflict", END)
    workflow.add_edge("empty_search", END)
    workflow.add_edge("missing_data", END)
    workflow.add_edge("error", END)
    workflow.add_edge("step_limit", END)
    workflow.add_edge("final", END)

    return workflow.compile()


class Coordinator:
    def __init__(
        self,
        reader_fn: Callable[[UUID, str], Union[Envelope[ReaderOutputPayload], ErrorEnvelope]],
        search_fn: Callable[[str, str], Union[Envelope[SearchOutputPayload], ErrorEnvelope]],
        action_fn: Callable[[UUID, ActionRequestPayload], Union[Envelope[ActionOutputPayload], ErrorEnvelope]],
        checker_fn: Callable[[UUID, CheckerRequestPayload], Union[Envelope[CheckerOutputPayload], ErrorEnvelope]],
    ):
        self.graph = create_coordinator_graph(reader_fn, search_fn, action_fn, checker_fn)

    def run(
        self,
        thread_id: str,
        message: str,
        document_ids: List[str],
        initial_step_count: int = 0,
    ):
        if not document_ids:
            return CoordinatorFinalPayload(
                thread_id=thread_id,
                message_id=str(uuid4()),
                answer="Dokumen diperlukan.",
                sources=[],
                drafts=[],
            )

        initial_state: CoordinatorState = {
            "thread_id": thread_id,
            "message": message,
            "document_ids": document_ids,
            "invoice_total": None,
            "contract_limit": None,
            "sources": [],
            "calculations": None,
            "action_output": None,
            "checker_output": None,
            "step_count": initial_step_count,
            "errors": [],
            "conflicting_limits": [],
            "final_output": None,
        }

        final_state = self.graph.invoke(initial_state)

        if final_state.get("final_output") is not None:
            return final_state["final_output"]

        if final_state.get("errors"):
            return CoordinatorFinalPayload(
                thread_id=thread_id,
                message_id=str(uuid4()),
                answer=_user_error_msg(),
                sources=final_state.get("sources", []),
                drafts=[],
            )

        return CoordinatorFinalPayload(
            thread_id=thread_id,
            message_id=str(uuid4()),
            answer="AGENT_STEP_LIMIT: Batas langkah agen tercapai.",
            sources=final_state.get("sources", []),
            drafts=[],
        )
