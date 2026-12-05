import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.conversation import MessageRole


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None


class CitationOut(BaseModel):
    kind: str = "document"
    document_id: uuid.UUID | None = None
    version_id: uuid.UUID | None = None
    chunk_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    title: str
    version_number: int | None = None
    similarity: float | None = None
    excerpt: str


class MessageOut(BaseModel):
    id: uuid.UUID
    role: MessageRole
    content: str
    evidence_note: str | None
    model_used: str | None
    created_at: datetime
    citations: list[CitationOut]

    model_config = {"from_attributes": True}


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut]
