import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal
from app.core.permissions import Principal, require_admin
from app.db import get_db
from app.models.document import Document
from app.models.review_issue import ReviewIssue, ReviewIssueStatus
from app.models.user import User
from app.schemas.review_issue import ReviewIssueOut, ScanResultOut
from app.services.audit import record_event
from app.services.document_quality import run_stale_document_scan

router = APIRouter(prefix="/api/review-issues", tags=["document-quality"])


async def _serialize(db: AsyncSession, issue: ReviewIssue) -> ReviewIssueOut:
    document = await db.get(Document, issue.document_id) if issue.document_id else None
    owner = await db.get(User, issue.routed_to) if issue.routed_to else None
    return ReviewIssueOut(
        id=issue.id,
        issue_type=issue.issue_type,
        document_id=issue.document_id,
        document_title=document.title if document else None,
        title=issue.title,
        detail=issue.detail,
        routed_to=issue.routed_to,
        routed_to_name=owner.full_name if owner else None,
        status=issue.status,
        created_at=issue.created_at,
        resolved_at=issue.resolved_at,
    )


@router.post("/scan", response_model=ScanResultOut, status_code=201)
async def trigger_scan(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> ScanResultOut:
    if not (principal.is_admin or principal.is_knowledge_editor):
        raise HTTPException(403, "Only an administrator or knowledge editor can run a document quality scan.")

    run, issues = await run_stale_document_scan(db, principal)
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="document_quality.scan",
        object_type="agent_run", object_id=str(run.id), metadata={"issues_created": len(issues)},
    )
    await db.commit()
    return ScanResultOut(run_id=run.id, issues_created=len(issues), issues=[await _serialize(db, i) for i in issues])


@router.get("", response_model=list[ReviewIssueOut])
async def list_review_issues(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[ReviewIssueOut]:
    stmt = select(ReviewIssue).where(ReviewIssue.org_id == principal.user.org_id)
    if not principal.is_admin:
        stmt = stmt.where(ReviewIssue.routed_to == principal.user.id)
    stmt = stmt.order_by(ReviewIssue.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return [await _serialize(db, i) for i in rows]


@router.post("/{issue_id}/resolve", response_model=ReviewIssueOut)
async def resolve_issue(
    issue_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> ReviewIssueOut:
    issue = await db.get(ReviewIssue, issue_id)
    if not issue or issue.org_id != principal.user.org_id:
        raise HTTPException(404, "Review issue not found.")
    if not (principal.is_admin or issue.routed_to == principal.user.id):
        raise HTTPException(403, "Only the routed owner or an administrator can resolve this issue.")

    issue.status = ReviewIssueStatus.RESOLVED
    issue.resolved_at = datetime.now(timezone.utc)
    issue.resolved_by = principal.user.id
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="review_issue.resolved",
        object_type="review_issue", object_id=str(issue.id),
    )
    await db.commit()
    return await _serialize(db, issue)


@router.post("/{issue_id}/dismiss", response_model=ReviewIssueOut)
async def dismiss_issue(
    issue_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> ReviewIssueOut:
    issue = await db.get(ReviewIssue, issue_id)
    if not issue or issue.org_id != principal.user.org_id:
        raise HTTPException(404, "Review issue not found.")
    if not (principal.is_admin or issue.routed_to == principal.user.id):
        raise HTTPException(403, "Only the routed owner or an administrator can dismiss this issue.")

    issue.status = ReviewIssueStatus.DISMISSED
    issue.resolved_at = datetime.now(timezone.utc)
    issue.resolved_by = principal.user.id
    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="review_issue.dismissed",
        object_type="review_issue", object_id=str(issue.id),
    )
    await db.commit()
    return await _serialize(db, issue)
