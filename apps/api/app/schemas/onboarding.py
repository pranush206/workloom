import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class TemplateTaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class TemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    tasks: list[TemplateTaskIn] = Field(default_factory=list)


class TemplateTaskOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    order_index: int


class TemplateOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    created_at: datetime
    tasks: list[TemplateTaskOut]


class AssignmentCreate(BaseModel):
    template_id: uuid.UUID
    employee_id: uuid.UUID


class TaskOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    order_index: int
    is_complete: bool
    completed_at: datetime | None


class AssignmentOut(BaseModel):
    id: uuid.UUID
    template_id: uuid.UUID
    template_name: str
    employee_id: uuid.UUID
    employee_name: str
    assigned_by: uuid.UUID
    created_at: datetime
    tasks: list[TaskOut]
    progress_percent: int


class TaskUpdate(BaseModel):
    is_complete: bool
