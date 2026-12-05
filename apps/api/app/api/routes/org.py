from pydantic import BaseModel
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db import get_db
from app.models.department import Department
from app.models.organization import Organization
from app.models.user import User

router = APIRouter(prefix="/api/org", tags=["organization"])


class OrgStats(BaseModel):
    organization_name: str
    user_count: int
    active_user_count: int
    department_count: int


@router.get("/stats", response_model=OrgStats)
async def org_stats(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> OrgStats:
    org = (await db.execute(select(Organization).where(Organization.id == user.org_id))).scalar_one()
    user_count = (
        await db.execute(select(func.count()).select_from(User).where(User.org_id == user.org_id))
    ).scalar_one()
    active_user_count = (
        await db.execute(
            select(func.count()).select_from(User).where(User.org_id == user.org_id, User.is_active.is_(True))
        )
    ).scalar_one()
    department_count = (
        await db.execute(select(func.count()).select_from(Department).where(Department.org_id == user.org_id))
    ).scalar_one()

    return OrgStats(
        organization_name=org.display_name,
        user_count=user_count,
        active_user_count=active_user_count,
        department_count=department_count,
    )
