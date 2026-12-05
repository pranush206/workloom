"""Deterministic approval routing. No model, agent, or user-supplied field ever decides who the
approver is or whether a request is approved — this is plain backend logic, per the product
requirement that "the model must not approve its own request or bypass a required approver."
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.department import UserDepartment
from app.models.user import User


async def resolve_approver(db: AsyncSession, requester: User, department_id: uuid.UUID | None) -> uuid.UUID | None:
    """Returns the user id who must approve, or None meaning "any administrator may act" — used
    when there's no department (or no manager other than the requester themselves).
    """
    if department_id is None:
        return None

    managers = (
        await db.execute(
            select(UserDepartment.user_id).where(
                UserDepartment.department_id == department_id,
                UserDepartment.is_manager.is_(True),
                UserDepartment.user_id != requester.id,
            )
        )
    ).scalars().all()

    return managers[0] if managers else None
