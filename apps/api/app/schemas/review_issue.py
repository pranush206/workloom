import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.review_issue import ReviewIssueStatus, ReviewIssueType


class ReviewIssueOut(BaseModel):
    id: uuid.UUID
    issue_type: ReviewIssueType
    document_id: uuid.UUID | None
    document_title: str | None
    title: str
    detail: str
    routed_to: uuid.UUID | None
    routed_to_name: str | None
    status: ReviewIssueStatus
    created_at: datetime
    resolved_at: datetime | None


class ScanResultOut(BaseModel):
    run_id: uuid.UUID
    issues_created: int
    issues: list[ReviewIssueOut]
