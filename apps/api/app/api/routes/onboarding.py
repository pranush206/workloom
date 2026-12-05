import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal
from app.core.permissions import Principal, require_admin
from app.db import get_db
from app.models.department import UserDepartment
from app.models.onboarding import OnboardingAssignment, OnboardingTask, OnboardingTemplate, OnboardingTemplateTask
from app.models.user import User
from app.schemas.onboarding import (
    AssignmentCreate,
    AssignmentOut,
    TaskOut,
    TaskUpdate,
    TemplateCreate,
    TemplateOut,
    TemplateTaskOut,
)
from app.services.audit import record_event
from app.services.notifications import notify

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])


def _serialize_template(template: OnboardingTemplate) -> TemplateOut:
    return TemplateOut(
        id=template.id,
        name=template.name,
        description=template.description,
        created_at=template.created_at,
        tasks=[
            TemplateTaskOut(id=t.id, title=t.title, description=t.description, order_index=t.order_index)
            for t in template.tasks
        ],
    )


async def _serialize_assignment(db: AsyncSession, assignment: OnboardingAssignment) -> AssignmentOut:
    await db.refresh(assignment)
    template = await db.get(OnboardingTemplate, assignment.template_id)
    employee = await db.get(User, assignment.employee_id)
    tasks = (
        (
            await db.execute(
                select(OnboardingTask)
                .where(OnboardingTask.assignment_id == assignment.id)
                .order_by(OnboardingTask.order_index)
            )
        )
        .scalars()
        .all()
    )
    task_out = [
        TaskOut(id=t.id, title=t.title, description=t.description, order_index=t.order_index, is_complete=t.is_complete, completed_at=t.completed_at)
        for t in tasks
    ]
    done = sum(1 for t in tasks if t.is_complete)
    progress = round(100 * done / len(tasks)) if tasks else 0

    return AssignmentOut(
        id=assignment.id,
        template_id=assignment.template_id,
        template_name=template.name if template else "(deleted template)",
        employee_id=assignment.employee_id,
        employee_name=employee.full_name if employee else "(deleted user)",
        assigned_by=assignment.assigned_by,
        created_at=assignment.created_at,
        tasks=task_out,
        progress_percent=progress,
    )


@router.post("/templates", response_model=TemplateOut, status_code=201)
async def create_template(
    payload: TemplateCreate, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> TemplateOut:
    require_admin(principal)

    template = OnboardingTemplate(
        org_id=principal.user.org_id, name=payload.name, description=payload.description, created_by=principal.user.id
    )
    db.add(template)
    await db.flush()
    for i, task in enumerate(payload.tasks):
        db.add(OnboardingTemplateTask(template_id=template.id, title=task.title, description=task.description, order_index=i))
    await db.flush()
    await db.refresh(template, attribute_names=["tasks"])

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="onboarding_template.created",
        object_type="onboarding_template", object_id=str(template.id), metadata={"name": template.name},
    )
    await db.commit()
    return _serialize_template(template)


@router.get("/templates", response_model=list[TemplateOut])
async def list_templates(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[TemplateOut]:
    rows = (
        (
            await db.execute(
                select(OnboardingTemplate).where(OnboardingTemplate.org_id == principal.user.org_id)
            )
        )
        .scalars()
        .all()
    )
    out = []
    for t in rows:
        await db.refresh(t, attribute_names=["tasks"])
        out.append(_serialize_template(t))
    return out


@router.post("/assignments", response_model=AssignmentOut, status_code=201)
async def create_assignment(
    payload: AssignmentCreate, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> AssignmentOut:
    require_admin(principal)

    template = await db.get(OnboardingTemplate, payload.template_id)
    if not template or template.org_id != principal.user.org_id:
        raise HTTPException(404, "Template not found.")
    employee = await db.get(User, payload.employee_id)
    if not employee or employee.org_id != principal.user.org_id:
        raise HTTPException(404, "Employee not found.")

    existing = (
        await db.execute(
            select(OnboardingAssignment).where(
                OnboardingAssignment.template_id == payload.template_id,
                OnboardingAssignment.employee_id == payload.employee_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        return await _serialize_assignment(db, existing)

    await db.refresh(template, attribute_names=["tasks"])
    assignment = OnboardingAssignment(
        org_id=principal.user.org_id, template_id=template.id, employee_id=employee.id, assigned_by=principal.user.id
    )
    db.add(assignment)
    await db.flush()
    for t in template.tasks:
        db.add(
            OnboardingTask(
                assignment_id=assignment.id, template_task_id=t.id, title=t.title, description=t.description, order_index=t.order_index
            )
        )
    await db.flush()

    await notify(
        db, org_id=principal.user.org_id, user_id=employee.id, type="onboarding.assigned",
        title=f"Onboarding started: {template.name}", body="Your onboarding checklist is ready.",
        link="/onboarding",
    )
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="onboarding_assignment.created",
        object_type="onboarding_assignment", object_id=str(assignment.id),
        metadata={"template": template.name, "employee": employee.full_name},
    )
    await db.commit()
    return await _serialize_assignment(db, assignment)


@router.get("/assignments", response_model=list[AssignmentOut])
async def list_assignments(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[AssignmentOut]:
    stmt = select(OnboardingAssignment).where(OnboardingAssignment.org_id == principal.user.org_id)
    if not principal.is_admin:
        managed = principal.managed_department_ids
        if managed:
            team_ids = (
                await db.execute(
                    select(UserDepartment.user_id).where(UserDepartment.department_id.in_(managed))
                )
            ).scalars().all()
            allowed_ids = set(team_ids) | {principal.user.id}
        else:
            allowed_ids = {principal.user.id}
        stmt = stmt.where(OnboardingAssignment.employee_id.in_(allowed_ids))
    stmt = stmt.order_by(OnboardingAssignment.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return [await _serialize_assignment(db, a) for a in rows]


@router.patch("/tasks/{task_id}", response_model=AssignmentOut)
async def update_task(
    task_id: uuid.UUID,
    payload: TaskUpdate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AssignmentOut:
    task = await db.get(OnboardingTask, task_id)
    if not task:
        raise HTTPException(404, "Task not found.")
    assignment = await db.get(OnboardingAssignment, task.assignment_id)
    if not assignment or assignment.org_id != principal.user.org_id:
        raise HTTPException(404, "Task not found.")
    if assignment.employee_id != principal.user.id and not principal.is_admin:
        raise HTTPException(403, "Only the assigned employee can update this task.")

    task.is_complete = payload.is_complete
    task.completed_at = datetime.now(timezone.utc) if payload.is_complete else None
    await db.flush()

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="onboarding_task.updated",
        object_type="onboarding_task", object_id=str(task.id), metadata={"is_complete": payload.is_complete},
    )
    await db.commit()
    return await _serialize_assignment(db, assignment)
