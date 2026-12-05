import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import RequestStatus


class Request(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Equipment and access requests. Approver routing and approval/rejection are deterministic
    backend logic — no model ever approves a request (see app/services/workflow.py)."""

    __tablename__ = "requests"
    __table_args__ = (UniqueConstraint("requester_id", "idempotency_key", name="uq_request_idempotency"),)

    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True)
    requester_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id"), default=None)

    request_type: Mapped[str] = mapped_column(String(20))  # "equipment" | "access"
    title: Mapped[str] = mapped_column(String(200))
    details: Mapped[str] = mapped_column(Text, default="")

    status: Mapped[RequestStatus] = mapped_column(Enum(RequestStatus, name="request_status"), default=RequestStatus.PENDING_APPROVAL)

    # Null approver_id means "any administrator may act" (fallback when no department manager exists
    # or the resolved manager is the requester themselves — see resolve_approver()).
    approver_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), default=None)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    decision_note: Mapped[str | None] = mapped_column(Text, default=None)

    fulfilled_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), default=None)
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    fulfillment_note: Mapped[str | None] = mapped_column(Text, default=None)

    idempotency_key: Mapped[str] = mapped_column(String(100))
