import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import AgentRunStatus


class AgentRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One row per agent invocation, for the Agent Activity page (product spec section 16).
    Token counts come directly from the model provider's own response — never estimated or
    fabricated; cost is left null when the provider doesn't report one (e.g. a local Ollama model),
    and the UI says so rather than inventing a number.
    """

    __tablename__ = "agent_runs"

    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    agent: Mapped[str] = mapped_column(String(40))  # "knowledge" | "project" | "document_quality"
    task_summary: Mapped[str] = mapped_column(String(500))
    status: Mapped[AgentRunStatus] = mapped_column(Enum(AgentRunStatus, name="agent_run_status"), default=AgentRunStatus.RUNNING)

    tool_calls: Mapped[list] = mapped_column(JSONB, default=list)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("conversations.id"), default=None)

    model_used: Mapped[str | None] = mapped_column(String(120), default=None)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, default=None)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, default=None)

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    duration_ms: Mapped[int | None] = mapped_column(Integer, default=None)

    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    result_summary: Mapped[str | None] = mapped_column(Text, default=None)
