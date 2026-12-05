import uuid

from pydantic import BaseModel, Field


class ProjectRefOut(BaseModel):
    id: uuid.UUID
    name: str


class PersonOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    title: str | None
    department_names: list[str]
    skills: list[str]
    owned_projects: list[ProjectRefOut]
    assigned_task_count: int


class SkillsUpdate(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=30)


class ExpertMatchOut(BaseModel):
    person: PersonOut
    matched_skill: str
