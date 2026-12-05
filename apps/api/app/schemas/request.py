import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import RequestStatus


class RequestCreate(BaseModel):
    request_type: Literal["equipment", "access"]
    title: str = Field(min_length=1, max_length=200)
    details: str = Field(default="", max_length=4000)
    idempotency_key: str = Field(min_length=1, max_length=100)


class RequestDecision(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


class RequestOut(BaseModel):
    id: uuid.UUID
    requester_id: uuid.UUID
    requester_name: str
    department_id: uuid.UUID | None
    request_type: str
    title: str
    details: str
    status: RequestStatus
    approver_id: uuid.UUID | None
    decided_by: uuid.UUID | None
    decided_at: datetime | None
    decision_note: str | None
    fulfilled_by: uuid.UUID | None
    fulfilled_at: datetime | None
    fulfillment_note: str | None
    created_at: datetime
    updated_at: datetime
    can_decide: bool
    can_fulfill: bool
