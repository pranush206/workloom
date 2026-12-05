import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal
from app.core.permissions import Principal
from app.db import get_db
from app.models.department import Department, UserDepartment
from app.models.people import UserSkill
from app.models.project import Project, ProjectTask
from app.models.user import User
from app.schemas.people import ExpertMatchOut, PersonOut, ProjectRefOut, SkillsUpdate
from app.services.audit import record_event

router = APIRouter(prefix="/api/people", tags=["people"])


async def _person_out(db: AsyncSession, user: User) -> PersonOut:
    dept_rows = (
        await db.execute(
            select(Department.name)
            .join(UserDepartment, UserDepartment.department_id == Department.id)
            .where(UserDepartment.user_id == user.id)
        )
    ).scalars().all()

    skills = (await db.execute(select(UserSkill.skill).where(UserSkill.user_id == user.id))).scalars().all()

    owned = (await db.execute(select(Project).where(Project.owner_id == user.id, Project.org_id == user.org_id))).scalars().all()

    assigned_count = (
        await db.execute(
            select(func.count())
            .select_from(ProjectTask)
            .join(Project, Project.id == ProjectTask.project_id)
            .where(ProjectTask.assignee_id == user.id, Project.org_id == user.org_id)
        )
    ).scalar_one()

    return PersonOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        title=user.title,
        department_names=list(dept_rows),
        skills=list(skills),
        owned_projects=[ProjectRefOut(id=p.id, name=p.name) for p in owned],
        assigned_task_count=assigned_count,
    )


@router.get("", response_model=list[PersonOut])
async def list_people(
    search: str | None = None,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[PersonOut]:
    stmt = select(User).where(User.org_id == principal.user.org_id, User.is_active.is_(True))
    if search:
        stmt = stmt.where(User.full_name.ilike(f"%{search}%"))
    rows = (await db.execute(stmt)).scalars().all()
    return [await _person_out(db, u) for u in rows]


@router.get("/experts", response_model=list[ExpertMatchOut])
async def find_experts(
    skill: str, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[ExpertMatchOut]:
    """Deterministic skill match, not an AI guess — the "evidence" for each result is the exact
    self-reported skill string that matched, per the product spec's requirement to explain expert
    suggestions with matching evidence."""
    rows = (
        await db.execute(
            select(UserSkill, User)
            .join(User, User.id == UserSkill.user_id)
            .where(User.org_id == principal.user.org_id, User.is_active.is_(True), UserSkill.skill.ilike(f"%{skill}%"))
        )
    ).all()
    out = []
    for user_skill, user in rows:
        out.append(ExpertMatchOut(person=await _person_out(db, user), matched_skill=user_skill.skill))
    return out


@router.get("/{user_id}", response_model=PersonOut)
async def get_person(
    user_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> PersonOut:
    user = await db.get(User, user_id)
    if not user or user.org_id != principal.user.org_id:
        raise HTTPException(404, "Person not found.")
    return await _person_out(db, user)


@router.put("/me/skills", response_model=PersonOut)
async def update_my_skills(
    payload: SkillsUpdate, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> PersonOut:
    await db.execute(UserSkill.__table__.delete().where(UserSkill.user_id == principal.user.id))
    seen = set()
    for raw in payload.skills:
        skill = raw.strip()
        if skill and skill.lower() not in seen:
            seen.add(skill.lower())
            db.add(UserSkill(user_id=principal.user.id, skill=skill))
    await db.flush()

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="user.skills_updated",
        object_type="user", object_id=str(principal.user.id), metadata={"skills": list(seen)},
    )
    await db.commit()
    return await _person_out(db, principal.user)
