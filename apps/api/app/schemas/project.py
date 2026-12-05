import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.project import ProjectStatus, TaskStatus


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    department_id: uuid.UUID | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    status: ProjectStatus | None = None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=4000)
    assignee_id: uuid.UUID | None = None
    due_date: date | None = None


class TaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    assignee_id: uuid.UUID | None = None
    status: TaskStatus | None = None
    due_date: date | None = None
    blocker_note: str | None = None


class TaskOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    assignee_id: uuid.UUID | None
    assignee_name: str | None
    status: TaskStatus
    due_date: date | None
    is_overdue: bool
    blocker_note: str | None
    proposed: bool
    external_url: str | None = None
    created_at: datetime
    updated_at: datetime


class ProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    owner_id: uuid.UUID
    owner_name: str
    department_id: uuid.UUID | None
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime
    task_count: int
    done_count: int
    blocked_count: int
    overdue_count: int


class ProjectDetailOut(ProjectOut):
    tasks: list[TaskOut]
