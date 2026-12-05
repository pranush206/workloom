import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class ReviewIssueType(str, enum.Enum):
    STALE_DOCUMENT = "stale_document"
    DOCUMENTATION_GAP = "documentation_gap"


class ReviewIssueStatus(str, enum.Enum):
    OPEN = "open"
    DISMISSED = "dismissed"
    RESOLVED = "resolved"


class ReviewIssue(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Output of the Document Quality Agent. Always a suggestion routed to a human document owner —
    never an automatic edit to a document (product spec: "Treat conflict detection as a review
    suggestion. Never silently rewrite company policy.")."""

    __tablename__ = "review_issues"

    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True)
    issue_type: Mapped[ReviewIssueType] = mapped_column(Enum(ReviewIssueType, name="review_issue_type"))
    document_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("documents.id"), default=None)
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str] = mapped_column(Text)
    routed_to: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), default=None)
    status: Mapped[ReviewIssueStatus] = mapped_column(Enum(ReviewIssueStatus, name="review_issue_status"), default=ReviewIssueStatus.OPEN)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("agent_runs.id"), default=None)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), default=None)
