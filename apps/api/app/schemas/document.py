import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.enums import IngestionStatus, Visibility


class DocumentVersionOut(BaseModel):
    id: uuid.UUID
    version_number: int
    original_filename: str
    mime_type: str
    size_bytes: int
    status: IngestionStatus
    error_message: str | None
    uploaded_by: uuid.UUID
    created_at: datetime
    indexed_at: datetime | None

    model_config = {"from_attributes": True}


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    owner_id: uuid.UUID
    department_id: uuid.UUID | None
    visibility: Visibility
    tags: list[str]
    review_date: date | None
    is_stale: bool
    created_at: datetime
    updated_at: datetime
    current_version: DocumentVersionOut | None
    version_count: int

    model_config = {"from_attributes": True}


class DocumentCreateMeta(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    department_id: uuid.UUID | None = None
    visibility: Visibility = Visibility.ORG
    tags: list[str] = Field(default_factory=list)
    review_date: date | None = None


class UrlImportRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
    title: str | None = Field(default=None, max_length=300)
    department_id: uuid.UUID | None = None
    visibility: Visibility = Visibility.ORG
    tags: list[str] = Field(default_factory=list)


class DocumentMetaUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    tags: list[str] | None = None
    review_date: date | None = None
    clear_review_date: bool = False
