"""Document Quality Agent. Deterministic, like the Workflow Agent's approval routing — it flags
documents for human review and routes the issue to the owner. It never edits a document's content
or silently resolves anything; see ReviewIssue model docstring.
"""

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Principal
from app.models.agent_run import AgentRun
from app.models.document import Document
from app.models.enums import AgentRunStatus
from app.models.review_issue import ReviewIssue, ReviewIssueStatus, ReviewIssueType
from app.services.agent_runs import finish_run, log_tool_call, start_run
from app.services.notifications import notify


async def run_stale_document_scan(db: AsyncSession, principal: Principal) -> tuple[AgentRun, list[ReviewIssue]]:
    run = await start_run(db, principal, agent="document_quality", task_summary="Scan for documents past their review date")

    stale_docs = (
        (
            await db.execute(
                select(Document).where(
                    Document.org_id == principal.user.org_id,
                    Document.is_deleted.is_(False),
                    Document.review_date.is_not(None),
                    Document.review_date < date.today(),
                )
            )
        )
        .scalars()
        .all()
    )
    log_tool_call(run, "scan_review_dates", f"{len(stale_docs)} document(s) past their review date")

    created: list[ReviewIssue] = []
    for doc in stale_docs:
        existing = (
            await db.execute(
                select(ReviewIssue).where(
                    ReviewIssue.document_id == doc.id,
                    ReviewIssue.issue_type == ReviewIssueType.STALE_DOCUMENT,
                    ReviewIssue.status == ReviewIssueStatus.OPEN,
                )
            )
        ).scalar_one_or_none()
        if existing:
            continue

        issue = ReviewIssue(
            org_id=principal.user.org_id,
            issue_type=ReviewIssueType.STALE_DOCUMENT,
            document_id=doc.id,
            title=f"Review due: {doc.title}",
            detail=f"This document's review date ({doc.review_date.isoformat()}) has passed. Confirm it is still accurate or publish an update.",
            routed_to=doc.owner_id,
            agent_run_id=run.id,
        )
        db.add(issue)
        created.append(issue)
        await notify(
            db, org_id=principal.user.org_id, user_id=doc.owner_id, type="review_issue.opened",
            title=f"Review due: {doc.title}", body="Flagged by the Document Quality scan.", link="/knowledge",
        )

    await db.flush()
    log_tool_call(run, "create_review_issues", f"{len(created)} new issue(s) opened")
    await finish_run(
        db, run, status=AgentRunStatus.SUCCEEDED,
        result_summary=f"{len(created)} new review issue(s) from {len(stale_docs)} stale document(s).",
    )
    return run, created
