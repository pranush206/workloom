"""Project Agent: answers questions about real project/task records. Every factual claim is backed
by an actual row — see ProjectReference below, which becomes a Citation the same way a document
passage does, so "link every factual status claim to underlying records" holds for both agents.
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Principal
from app.models.project import Project, ProjectTask, TaskStatus
from app.models.user import User

PROJECT_KEYWORDS = ("project", "blocker", "blocked", "overdue", "task", "status update", "my tasks")


@dataclass
class ProjectReference:
    project_id: str
    task_id: str | None
    title: str
    excerpt: str


async def looks_like_project_question(db: AsyncSession, principal: Principal, question: str) -> bool:
    lowered = question.lower()
    if any(keyword in lowered for keyword in PROJECT_KEYWORDS):
        return True
    names = (await db.execute(select(Project.name).where(Project.org_id == principal.user.org_id))).scalars().all()
    return any(name.lower() in lowered for name in names if name)


async def gather_project_context(
    db: AsyncSession, principal: Principal, question: str
) -> tuple[str, list[ProjectReference]]:
    lowered = question.lower()
    projects = (
        (await db.execute(select(Project).where(Project.org_id == principal.user.org_id))).scalars().all()
    )

    matched_project = next((p for p in projects if p.name.lower() in lowered), None)
    mine_only = any(w in lowered for w in ("my task", "my blocker", "assigned to me", "what am i"))

    if matched_project:
        scope_projects = [matched_project]
    else:
        scope_projects = projects

    lines: list[str] = []
    references: list[ProjectReference] = []

    for project in scope_projects:
        tasks = (
            (
                await db.execute(
                    select(ProjectTask).where(ProjectTask.project_id == project.id, ProjectTask.proposed.is_(False))
                )
            )
            .scalars()
            .all()
        )
        if mine_only:
            tasks = [t for t in tasks if t.assignee_id == principal.user.id]
            if not tasks:
                continue

        owner = await db.get(User, project.owner_id)
        lines.append(f"Project: {project.name} (status: {project.status.value}, owner: {owner.full_name if owner else 'unknown'})")
        if project.description:
            lines.append(f"  Description: {project.description}")

        if not tasks:
            lines.append("  No tasks recorded yet.")
            continue

        for task in tasks:
            assignee = await db.get(User, task.assignee_id) if task.assignee_id else None
            overdue = " OVERDUE" if task.due_date and task.due_date < date.today() and task.status != TaskStatus.DONE else ""
            due = f", due {task.due_date.isoformat()}" if task.due_date else ""
            blocker = f" — blocked: {task.blocker_note}" if task.status == TaskStatus.BLOCKED and task.blocker_note else ""
            line = f"  Task: {task.title} [{task.status.value}{overdue}{due}] assignee: {assignee.full_name if assignee else 'unassigned'}{blocker}"
            lines.append(line)
            references.append(
                ProjectReference(
                    project_id=str(project.id),
                    task_id=str(task.id),
                    title=f"{project.name} — {task.title}",
                    excerpt=line.strip(),
                )
            )

        # The project itself is also a referenceable record (for "no tasks" or project-level claims).
        references.append(
            ProjectReference(project_id=str(project.id), task_id=None, title=project.name, excerpt=lines[-len(tasks) - 1] if tasks else lines[-1])
        )

    if not lines:
        return "No matching project or task records were found for this question.", []

    return "\n".join(lines), references
