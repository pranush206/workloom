import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class OnboardingTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "onboarding_templates"

    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))

    tasks: Mapped[list["OnboardingTemplateTask"]] = relationship(
        back_populates="template", cascade="all, delete-orphan", order_by="OnboardingTemplateTask.order_index"
    )


class OnboardingTemplateTask(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "onboarding_template_tasks"

    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("onboarding_templates.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    order_index: Mapped[int] = mapped_column(Integer, default=0)

    template: Mapped["OnboardingTemplate"] = relationship(back_populates="tasks")


class OnboardingAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "onboarding_assignments"
    __table_args__ = (UniqueConstraint("template_id", "employee_id", name="uq_onboarding_assignment"),)

    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True)
    template_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("onboarding_templates.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    assigned_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))

    tasks: Mapped[list["OnboardingTask"]] = relationship(
        back_populates="assignment", cascade="all, delete-orphan", order_by="OnboardingTask.order_index"
    )


class OnboardingTask(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "onboarding_tasks"

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("onboarding_assignments.id", ondelete="CASCADE"), index=True
    )
    template_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("onboarding_template_tasks.id"), default=None
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    is_complete: Mapped[bool] = mapped_column(default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    assignment: Mapped["OnboardingAssignment"] = relationship(back_populates="tasks")
