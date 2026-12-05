"""Central server-side authorization. Every route must go through a Principal check here —
the frontend hiding a button is never treated as an access control.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.department import UserDepartment
from app.models.enums import Role
from app.models.user import RoleGrant, User


@dataclass
class Principal:
    user: User
    roles: set[Role] = field(default_factory=set)
    managed_department_ids: set[uuid.UUID] = field(default_factory=set)
    member_department_ids: set[uuid.UUID] = field(default_factory=set)

    @property
    def is_admin(self) -> bool:
        return Role.ADMIN in self.roles

    @property
    def is_auditor(self) -> bool:
        return Role.AUDITOR in self.roles

    @property
    def is_knowledge_editor(self) -> bool:
        return Role.KNOWLEDGE_EDITOR in self.roles

    def manages_department(self, department_id: uuid.UUID) -> bool:
        return self.is_admin or department_id in self.managed_department_ids

    def is_member_of(self, department_id: uuid.UUID) -> bool:
        return self.is_admin or department_id in self.member_department_ids


async def load_principal(db: AsyncSession, user: User) -> Principal:
    role_rows = (await db.execute(select(RoleGrant).where(RoleGrant.user_id == user.id))).scalars().all()
    roles = {r.role for r in role_rows}
    managed = {r.department_id for r in role_rows if r.role == Role.MANAGER and r.department_id}

    membership_rows = (
        (await db.execute(select(UserDepartment).where(UserDepartment.user_id == user.id))).scalars().all()
    )
    member_depts = {m.department_id for m in membership_rows}
    managed |= {m.department_id for m in membership_rows if m.is_manager}

    return Principal(
        user=user,
        roles=roles,
        managed_department_ids=managed,
        member_department_ids=member_depts,
    )


class PermissionDenied(Exception):
    def __init__(self, message: str = "You do not have permission to perform this action."):
        self.message = message
        super().__init__(message)


def require_admin(principal: Principal) -> None:
    if not principal.is_admin:
        raise PermissionDenied("Administrator role required.")


def require_manager_of(principal: Principal, department_id: uuid.UUID) -> None:
    if not principal.manages_department(department_id):
        raise PermissionDenied("You do not manage this department.")
