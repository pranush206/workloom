from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentVersion
from app.schemas.document import DocumentOut, DocumentVersionOut


async def serialize_document(db: AsyncSession, document: Document) -> DocumentOut:
    # A prior flush/commit in this request may have left server-computed columns (updated_at's
    # onupdate) expired; refresh explicitly so attribute access below never triggers an implicit
    # lazy load outside of SQLAlchemy's async greenlet context.
    await db.refresh(document)

    current_version = None
    if document.current_version_id:
        version = await db.get(DocumentVersion, document.current_version_id)
        if version:
            current_version = DocumentVersionOut.model_validate(version)

    version_count = (
        await db.execute(
            select(func.count()).select_from(DocumentVersion).where(DocumentVersion.document_id == document.id)
        )
    ).scalar_one()

    return DocumentOut(
        id=document.id,
        title=document.title,
        owner_id=document.owner_id,
        department_id=document.department_id,
        visibility=document.visibility,
        tags=document.tags,
        review_date=document.review_date,
        is_stale=bool(document.review_date and document.review_date < date.today()),
        created_at=document.created_at,
        updated_at=document.updated_at,
        current_version=current_version,
        version_count=version_count,
    )
