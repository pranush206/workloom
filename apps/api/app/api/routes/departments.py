import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal, get_current_user
from app.core.permissions import Principal, require_admin
from app.db import get_db
from app.models.department import Department, UserDepartment
from app.models.user import User
from app.schemas.org import DepartmentCreate, DepartmentOut
from app.services.audit import record_event

router = APIRouter(prefix="/api/departments", tags=["departments"])


class DepartmentMemberOut(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    is_manager: bool


class DepartmentMemberUpdate(BaseModel):
    is_manager: bool


@router.get("", response_model=list[DepartmentOut])
async def list_departments(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> list[DepartmentOut]:
    rows = (await db.execute(select(Department).where(Department.org_id == user.org_id))).scalars().all()
    return [DepartmentOut.model_validate(r) for r in rows]


@router.post("", response_model=DepartmentOut, status_code=201)
async def create_department(
    payload: DepartmentCreate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> DepartmentOut:
    require_admin(principal)

    dept = Department(org_id=principal.user.org_id, name=payload.name, parent_id=payload.parent_id)
    db.add(dept)
    await db.flush()
    await record_event(
        db,
        org_id=principal.user.org_id,
        actor_user_id=principal.user.id,
        action="department.created",
        object_type="department",
        object_id=str(dept.id),
        metadata={"name": dept.name},
    )
    await db.commit()
    return DepartmentOut.model_validate(dept)


@router.get("/{department_id}/members", response_model=list[DepartmentMemberOut])
async def list_department_members(
    department_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[DepartmentMemberOut]:
    rows = (
        await db.execute(select(UserDepartment).where(UserDepartment.department_id == department_id))
    ).scalars().all()
    out = []
    for row in rows:
        user = await db.get(User, row.user_id)
        if user and user.org_id == principal.user.org_id:
            out.append(DepartmentMemberOut(user_id=user.id, full_name=user.full_name, email=user.email, is_manager=row.is_manager))
    return out


@router.patch("/{department_id}/members/{user_id}", response_model=DepartmentMemberOut)
async def update_department_member(
    department_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: DepartmentMemberUpdate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> DepartmentMemberOut:
    require_admin(principal)

    membership = await db.get(UserDepartment, (user_id, department_id))
    if not membership:
        raise HTTPException(404, "That user is not a member of this department yet — add them in Administration first.")

    membership.is_manager = payload.is_manager
    user = await db.get(User, user_id)

    await record_event(
        db,
        org_id=principal.user.org_id,
        actor_user_id=principal.user.id,
        action="department.member_updated",
        object_type="department",
        object_id=str(department_id),
        metadata={"user_id": str(user_id), "is_manager": payload.is_manager},
    )
    await db.commit()
    return DepartmentMemberOut(user_id=user_id, full_name=user.full_name, email=user.email, is_manager=payload.is_manager)
