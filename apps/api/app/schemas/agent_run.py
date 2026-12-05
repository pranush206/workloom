import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import AgentRunStatus


class AgentRunOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_name: str
    agent: str
    task_summary: str
    status: AgentRunStatus
    tool_calls: list[dict]
    conversation_id: uuid.UUID | None
    model_used: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    error_message: str | None
    result_summary: str | None
