"""FastAPI router for agent logs (GET /api/v1/logs) — admin only."""

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.auth import get_current_user
from app.db import get_db
from app.errors import forbidden_error
from app.models.log import AgentLog
from app.models.user import User

router = APIRouter()


@router.get("/api/v1/logs")
async def get_logs(
    db=Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return recent agent_log entries. Only role 'admin' may access."""
    if current_user.role != "admin":
        raise forbidden_error("Hanya admin yang dapat melihat log.")

    rows = db.execute(
        select(AgentLog).order_by(AgentLog.created_at.desc()).limit(100)
    ).scalars().all()

    return {
        "agent_logs": [
            {
                "id": str(log.id),
                "thread_id": str(log.thread_id),
                "task_id": str(log.task_id),
                "agent": log.agent,
                "step": log.step,
                "status": log.status,
                "error_code": log.error_code,
                "prompt_tokens": log.prompt_tokens,
                "completion_tokens": log.completion_tokens,
                "latency_ms": log.latency_ms,
                "cost_usd": log.cost_usd,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in rows
        ]
    }

