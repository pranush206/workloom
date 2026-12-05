from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal
from app.core.permissions import Principal, require_admin
from app.core.security import hash_password
from app.db import get_db
from app.models.department import UserDepartment
from app.models.enums import AuthProvider
from app.models.user import RoleGrant, User
from app.schemas.auth import UserOut
from app.schemas.org import UserCreate, UserUpdate
from app.services.audit import record_event
from app.services.users import email_in_use, serialize_user

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserOut])
async def list_users(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[UserOut]:
    rows = (await db.execute(select(User).where(User.org_id == principal.user.org_id))).scalars().all()
    return [await serialize_user(db, u) for u in rows]


@router.post("", response_model=UserOut, status_code=201)
async def create_user(
    payload: UserCreate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    require_admin(principal)

    if await email_in_use(db, payload.email.lower(), principal.user.org_id):
        raise HTTPException(409, "A user with this email already exists.")

    user = User(
        org_id=principal.user.org_id,
        email=payload.email.lower(),
        full_name=payload.full_name,
        title=payload.title,
        password_hash=hash_password(payload.temporary_password),
        auth_provider=AuthProvider.LOCAL,
    )
    db.add(user)
    await db.flush()

    for role_in in payload.roles:
        db.add(RoleGrant(user_id=user.id, role=role_in.role, department_id=role_in.department_id))
    for dept_id in payload.department_ids:
        db.add(UserDepartment(user_id=user.id, department_id=dept_id))
    await db.flush()

    await record_event(
        db,
        org_id=principal.user.org_id,
        actor_user_id=principal.user.id,
        action="user.created",
        object_type="user",
        object_id=str(user.id),
        metadata={"email": user.email},
    )
    await db.commit()
    return await serialize_user(db, user)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: str,
    payload: UserUpdate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    require_admin(principal)

    target = (
        await db.execute(select(User).where(User.id == user_id, User.org_id == principal.user.org_id))
    ).scalar_one_or_none()
    if not target:
        raise HTTPException(404, "User not found.")

    if payload.full_name is not None:
        target.full_name = payload.full_name
    if payload.title is not None:
        target.title = payload.title
    if payload.is_active is not None:
        target.is_active = payload.is_active

    if payload.roles is not None:
        await db.execute(RoleGrant.__table__.delete().where(RoleGrant.user_id == target.id))
        for role_in in payload.roles:
            db.add(RoleGrant(user_id=target.id, role=role_in.role, department_id=role_in.department_id))

    if payload.department_ids is not None:
        await db.execute(UserDepartment.__table__.delete().where(UserDepartment.user_id == target.id))
        for dept_id in payload.department_ids:
            db.add(UserDepartment(user_id=target.id, department_id=dept_id))

    await db.flush()
    await record_event(
        db,
        org_id=principal.user.org_id,
        actor_user_id=principal.user.id,
        action="user.updated",
        object_type="user",
        object_id=str(target.id),
    )
    await db.commit()
    return await serialize_user(db, target)
