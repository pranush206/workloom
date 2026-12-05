from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal
from app.core.permissions import Principal
from app.db import get_db
from app.models.agent_run import AgentRun
from app.models.user import User
from app.schemas.agent_run import AgentRunOut

router = APIRouter(prefix="/api/agent-runs", tags=["agent-activity"])


@router.get("", response_model=list[AgentRunOut])
async def list_agent_runs(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[AgentRunOut]:
    stmt = select(AgentRun).where(AgentRun.org_id == principal.user.org_id)
    if not (principal.is_admin or principal.is_auditor):
        stmt = stmt.where(AgentRun.user_id == principal.user.id)
    stmt = stmt.order_by(AgentRun.started_at.desc()).limit(200)

    rows = (await db.execute(stmt)).scalars().all()
    out = []
    for run in rows:
        user = await db.get(User, run.user_id)
        out.append(
            AgentRunOut(
                id=run.id,
                user_id=run.user_id,
                user_name=user.full_name if user else "(deleted user)",
                agent=run.agent,
                task_summary=run.task_summary,
                status=run.status,
                tool_calls=run.tool_calls or [],
                conversation_id=run.conversation_id,
                model_used=run.model_used,
                prompt_tokens=run.prompt_tokens,
                completion_tokens=run.completion_tokens,
                started_at=run.started_at,
                finished_at=run.finished_at,
                duration_ms=run.duration_ms,
                error_message=run.error_message,
                result_summary=run.result_summary,
            )
        )
    return out
