import uuid

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import Role


class DepartmentOut(BaseModel):
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None

    model_config = {"from_attributes": True}


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    parent_id: uuid.UUID | None = None


class RoleGrantIn(BaseModel):
    role: Role
    department_id: uuid.UUID | None = None


class UserCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    title: str | None = None
    temporary_password: str = Field(min_length=10, max_length=200)
    roles: list[RoleGrantIn] = Field(default_factory=list)
    department_ids: list[uuid.UUID] = Field(default_factory=list)


class UserUpdate(BaseModel):
    full_name: str | None = None
    title: str | None = None
    is_active: bool | None = None
    roles: list[RoleGrantIn] | None = None
    department_ids: list[uuid.UUID] | None = None
