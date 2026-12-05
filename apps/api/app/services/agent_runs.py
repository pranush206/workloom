import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Principal
from app.models.agent_run import AgentRun
from app.models.enums import AgentRunStatus


async def start_run(
    db: AsyncSession, principal: Principal, *, agent: str, task_summary: str, conversation_id: uuid.UUID | None = None
) -> AgentRun:
    run = AgentRun(
        org_id=principal.user.org_id,
        user_id=principal.user.id,
        agent=agent,
        task_summary=task_summary[:500],
        status=AgentRunStatus.RUNNING,
        conversation_id=conversation_id,
        started_at=datetime.now(timezone.utc),
        tool_calls=[],
    )
    db.add(run)
    await db.flush()
    return run


def log_tool_call(run: AgentRun, tool: str, detail: str) -> None:
    run.tool_calls = [*run.tool_calls, {"tool": tool, "detail": detail, "at": datetime.now(timezone.utc).isoformat()}]


async def finish_run(
    db: AsyncSession,
    run: AgentRun,
    *,
    status: AgentRunStatus,
    model_used: str | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    error_message: str | None = None,
    result_summary: str | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    run.status = status
    run.finished_at = now
    run.duration_ms = int((now - run.started_at).total_seconds() * 1000)
    run.model_used = model_used
    run.prompt_tokens = prompt_tokens
    run.completion_tokens = completion_tokens
    run.error_message = error_message
    run.result_summary = result_summary
    await db.commit()
