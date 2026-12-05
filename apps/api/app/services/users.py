import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.department import UserDepartment
from app.models.user import RoleGrant, User
from app.schemas.auth import UserOut


async def serialize_user(db: AsyncSession, user: User) -> UserOut:
    roles = (await db.execute(select(RoleGrant.role).where(RoleGrant.user_id == user.id))).scalars().all()
    memberships = (
        (await db.execute(select(UserDepartment).where(UserDepartment.user_id == user.id))).scalars().all()
    )
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        title=user.title,
        is_active=user.is_active,
        roles=list(dict.fromkeys(roles)),
        department_ids=[m.department_id for m in memberships],
        managed_department_ids=[m.department_id for m in memberships if m.is_manager],
    )


async def email_in_use(db: AsyncSession, email: str, org_id: uuid.UUID) -> bool:
    existing = (
        await db.execute(select(User.id).where(User.email == email, User.org_id == org_id))
    ).scalar_one_or_none()
    return existing is not None
