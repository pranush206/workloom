import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pydantic import BaseModel, Field

from app.config import get_settings
from app.core.deps import get_current_principal
from app.core.permissions import Principal
from app.db import get_db
from app.models.project import Project, ProjectTask, TaskStatus
from app.models.user import User
from app.schemas.project import ProjectCreate, ProjectDetailOut, ProjectOut, ProjectUpdate, TaskCreate, TaskOut, TaskUpdate
from app.services.audit import record_event
from app.services.integrations.github import GitHubIntegrationError, fetch_open_issues
from app.services.notifications import notify

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _can_manage_project(principal: Principal, project: Project) -> bool:
    return principal.is_admin or project.owner_id == principal.user.id


async def _task_out(db: AsyncSession, task: ProjectTask) -> TaskOut:
    assignee = await db.get(User, task.assignee_id) if task.assignee_id else None
    is_overdue = bool(task.due_date and task.due_date < date.today() and task.status != TaskStatus.DONE)
    return TaskOut(
        id=task.id,
        title=task.title,
        description=task.description,
        assignee_id=task.assignee_id,
        assignee_name=assignee.full_name if assignee else None,
        status=task.status,
        due_date=task.due_date,
        is_overdue=is_overdue,
        blocker_note=task.blocker_note,
        proposed=task.proposed,
        external_url=task.external_url,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


async def _project_out(db: AsyncSession, project: Project, with_tasks: bool = False):
    await db.refresh(project)
    owner = await db.get(User, project.owner_id)
    tasks = (
        (await db.execute(select(ProjectTask).where(ProjectTask.project_id == project.id))).scalars().all()
    )
    confirmed_tasks = [t for t in tasks if not t.proposed]
    done = sum(1 for t in confirmed_tasks if t.status == TaskStatus.DONE)
    blocked = sum(1 for t in confirmed_tasks if t.status == TaskStatus.BLOCKED)
    overdue = sum(1 for t in confirmed_tasks if t.due_date and t.due_date < date.today() and t.status != TaskStatus.DONE)

    base = dict(
        id=project.id,
        name=project.name,
        description=project.description,
        owner_id=project.owner_id,
        owner_name=owner.full_name if owner else "(deleted user)",
        department_id=project.department_id,
        status=project.status,
        created_at=project.created_at,
        updated_at=project.updated_at,
        task_count=len(confirmed_tasks),
        done_count=done,
        blocked_count=blocked,
        overdue_count=overdue,
    )
    if with_tasks:
        task_order = sorted(tasks, key=lambda t: t.created_at)
        return ProjectDetailOut(**base, tasks=[await _task_out(db, t) for t in task_order])
    return ProjectOut(**base)


@router.post("", response_model=ProjectOut, status_code=201)
async def create_project(
    payload: ProjectCreate, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> ProjectOut:
    project = Project(
        org_id=principal.user.org_id,
        name=payload.name,
        description=payload.description,
        owner_id=principal.user.id,
        department_id=payload.department_id,
    )
    db.add(project)
    await db.flush()
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="project.created",
        object_type="project", object_id=str(project.id), metadata={"name": project.name},
    )
    await db.commit()
    return await _project_out(db, project)


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[ProjectOut]:
    rows = (
        (await db.execute(select(Project).where(Project.org_id == principal.user.org_id).order_by(Project.created_at.desc())))
        .scalars()
        .all()
    )
    return [await _project_out(db, p) for p in rows]


async def _get_project(db: AsyncSession, principal: Principal, project_id: uuid.UUID) -> Project:
    project = await db.get(Project, project_id)
    if not project or project.org_id != principal.user.org_id:
        raise HTTPException(404, "Project not found.")
    return project


@router.get("/{project_id}", response_model=ProjectDetailOut)
async def get_project(
    project_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> ProjectDetailOut:
    project = await _get_project(db, principal, project_id)
    return await _project_out(db, project, with_tasks=True)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    project = await _get_project(db, principal, project_id)
    if not _can_manage_project(principal, project):
        raise HTTPException(403, "Only the project owner or an administrator can edit this project.")
    if payload.name is not None:
        project.name = payload.name
    if payload.description is not None:
        project.description = payload.description
    if payload.status is not None:
        project.status = payload.status
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="project.updated",
        object_type="project", object_id=str(project.id),
    )
    await db.commit()
    return await _project_out(db, project)


@router.post("/{project_id}/tasks", response_model=TaskOut, status_code=201)
async def create_task(
    project_id: uuid.UUID,
    payload: TaskCreate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    project = await _get_project(db, principal, project_id)
    if not _can_manage_project(principal, project):
        raise HTTPException(403, "Only the project owner or an administrator can add tasks.")

    task = ProjectTask(
        project_id=project.id,
        title=payload.title,
        description=payload.description,
        assignee_id=payload.assignee_id,
        due_date=payload.due_date,
        created_by=principal.user.id,
    )
    db.add(task)
    await db.flush()

    if payload.assignee_id and payload.assignee_id != principal.user.id:
        await notify(
            db, org_id=principal.user.org_id, user_id=payload.assignee_id, type="project.task_assigned",
            title=f"New task: {task.title}", body=f"Assigned to you in {project.name}.", link=f"/projects/{project.id}",
        )

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="project_task.created",
        object_type="project_task", object_id=str(task.id), metadata={"project_id": str(project.id)},
    )
    await db.commit()
    return await _task_out(db, task)


async def _get_task(db: AsyncSession, principal: Principal, task_id: uuid.UUID) -> tuple[ProjectTask, Project]:
    task = await db.get(ProjectTask, task_id)
    if not task:
        raise HTTPException(404, "Task not found.")
    project = await db.get(Project, task.project_id)
    if not project or project.org_id != principal.user.org_id:
        raise HTTPException(404, "Task not found.")
    return task, project


@router.patch("/tasks/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: uuid.UUID,
    payload: TaskUpdate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    task, project = await _get_task(db, principal, task_id)
    can_manage = _can_manage_project(principal, project)
    is_assignee = task.assignee_id == principal.user.id
    if not (can_manage or is_assignee):
        raise HTTPException(403, "Only the project owner, an administrator, or the assignee can update this task.")

    if payload.title is not None and can_manage:
        task.title = payload.title
    if payload.description is not None and can_manage:
        task.description = payload.description
    if payload.assignee_id is not None and can_manage:
        task.assignee_id = payload.assignee_id
    if payload.due_date is not None and can_manage:
        task.due_date = payload.due_date
    if payload.status is not None:
        task.status = payload.status
        if payload.status == TaskStatus.BLOCKED and payload.blocker_note:
            task.blocker_note = payload.blocker_note
        if payload.status != TaskStatus.BLOCKED:
            task.blocker_note = None
    if payload.blocker_note is not None:
        task.blocker_note = payload.blocker_note

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="project_task.updated",
        object_type="project_task", object_id=str(task.id),
        metadata={"status": task.status.value if payload.status else None},
    )
    await db.commit()
    return await _task_out(db, task)


@router.post("/tasks/{task_id}/confirm", response_model=TaskOut)
async def confirm_proposed_task(
    task_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> TaskOut:
    """Confirms a task the Project Agent proposed — it only becomes a real, counted task once a
    human does this. See product spec: agents "propose follow-up tasks for review."""
    task, project = await _get_task(db, principal, task_id)
    if not _can_manage_project(principal, project):
        raise HTTPException(403, "Only the project owner or an administrator can confirm proposed tasks.")
    if not task.proposed:
        raise HTTPException(409, "This task is not a pending proposal.")
    task.proposed = False
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="project_task.confirmed",
        object_type="project_task", object_id=str(task.id),
    )
    await db.commit()
    return await _task_out(db, task)


@router.delete("/tasks/{task_id}", status_code=204)
async def delete_task(
    task_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> None:
    task, project = await _get_task(db, principal, task_id)
    if not _can_manage_project(principal, project):
        raise HTTPException(403, "Only the project owner or an administrator can remove a task.")
    await db.delete(task)
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="project_task.deleted",
        object_type="project_task", object_id=str(task_id),
    )
    await db.commit()


class GitHubImportRequest(BaseModel):
    repo: str = Field(min_length=3, max_length=200, description="owner/repo")


class GitHubImportResult(BaseModel):
    fetched: int
    imported: int
    skipped_existing: int


@router.post("/{project_id}/import/github", response_model=GitHubImportResult, status_code=201)
async def import_github_issues(
    project_id: uuid.UUID,
    payload: GitHubImportRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> GitHubImportResult:
    """Project/support system integration (product spec section 13): imports a public GitHub
    repo's open issues as tasks on this project. Idempotent — re-running only imports issues that
    weren't already imported (see ProjectTask.external_ref)."""
    project = await _get_project(db, principal, project_id)
    if not _can_manage_project(principal, project):
        raise HTTPException(403, "Only the project owner or an administrator can import issues.")

    try:
        issues = await fetch_open_issues(get_settings(), payload.repo)
    except GitHubIntegrationError as exc:
        raise HTTPException(422, str(exc)) from exc

    existing_refs = set(
        (
            await db.execute(
                select(ProjectTask.external_ref).where(
                    ProjectTask.project_id == project.id, ProjectTask.external_ref.is_not(None)
                )
            )
        ).scalars().all()
    )

    imported = 0
    for issue in issues:
        if issue.external_ref in existing_refs:
            continue
        db.add(
            ProjectTask(
                project_id=project.id,
                title=f"[#{issue.number}] {issue.title}",
                description=issue.body[:4000],
                created_by=principal.user.id,
                external_ref=issue.external_ref,
                external_url=issue.html_url,
            )
        )
        imported += 1
    await db.flush()

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="project.github_import",
        object_type="project", object_id=str(project.id),
        metadata={"repo": payload.repo, "fetched": len(issues), "imported": imported},
    )
    await db.commit()
    return GitHubImportResult(fetched=len(issues), imported=imported, skipped_existing=len(issues) - imported)
