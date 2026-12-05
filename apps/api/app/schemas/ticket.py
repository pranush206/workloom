import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import TicketStatus


class TicketCreate(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    attempted_steps: str | None = Field(default=None, max_length=4000)
    source_conversation_id: uuid.UUID | None = None
    idempotency_key: str = Field(min_length=1, max_length=100)


class TicketCommentCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class TicketUpdate(BaseModel):
    status: TicketStatus | None = None
    assigned_to: uuid.UUID | None = None
    resolution_note: str | None = Field(default=None, max_length=2000)


class TicketCommentOut(BaseModel):
    id: uuid.UUID
    author_id: uuid.UUID
    author_name: str
    content: str
    created_at: datetime


class TicketOut(BaseModel):
    id: uuid.UUID
    requester_id: uuid.UUID
    requester_name: str
    subject: str
    description: str
    attempted_steps: str | None
    status: TicketStatus
    assigned_to: uuid.UUID | None
    resolution_note: str | None
    created_at: datetime
    updated_at: datetime
    comments: list[TicketCommentOut] = Field(default_factory=list)
