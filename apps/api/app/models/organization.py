import uuid

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class Organization(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200))
    display_name: Mapped[str] = mapped_column(String(200))
    logo_url: Mapped[str | None] = mapped_column(String(500), default=None)
    primary_color: Mapped[str | None] = mapped_column(String(20), default=None)
    retention_days: Mapped[int] = mapped_column(default=0)  # 0 = retain indefinitely

    users: Mapped[list["User"]] = relationship(back_populates="organization")  # noqa: F821
    departments: Mapped[list["Department"]] = relationship(back_populates="organization")  # noqa: F821
