import uuid

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import Role


class SetupStatus(BaseModel):
    is_configured: bool
    organization_name: str | None = None
    oidc_available: bool


class SetupRequest(BaseModel):
    organization_name: str = Field(min_length=1, max_length=200)
    admin_full_name: str = Field(min_length=1, max_length=200)
    admin_email: EmailStr
    admin_password: str = Field(min_length=10, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    title: str | None
    is_active: bool
    roles: list[Role]
    department_ids: list[uuid.UUID]
    managed_department_ids: list[uuid.UUID]

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    user: UserOut
