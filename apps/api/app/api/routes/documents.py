import json
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from rq import Retry
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal
from app.core.document_access import document_access_filter
from app.core.permissions import Principal, require_admin
from app.core.queue import get_ingestion_queue
from app.core.rate_limit import limiter
from app.db import get_db
from app.models.department import UserDepartment
from app.models.document import Document, DocumentChunk, DocumentVersion, IngestionJob
from app.models.enums import IngestionStatus, Visibility
from app.schemas.document import DocumentCreateMeta, DocumentMetaUpdate, DocumentOut, UrlImportRequest
from app.services.audit import record_event
from app.services.documents import serialize_document
from app.services.ingestion.parsers import MAX_FILE_SIZE_BYTES, SUPPORTED_MIME_TYPES
from app.services.ingestion.url_import import UrlImportError, fetch_url
from app.services.storage.base import StorageError
from app.services.storage.factory import get_storage_backend

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _enqueue_ingestion(db_sync_job_id: str) -> None:
    queue = get_ingestion_queue()
    queue.enqueue(
        "app.jobs.ingest.process_document_version",
        db_sync_job_id,
        retry=Retry(max=3, interval=[10, 30, 60]),
        job_timeout=600,
    )


async def _can_edit(principal: Principal, document: Document) -> None:
    if principal.is_admin or document.owner_id == principal.user.id:
        return
    if principal.is_knowledge_editor:
        return
    raise HTTPException(403, "You do not have permission to modify this document.")


async def _validate_meta(db: AsyncSession, principal: Principal, meta: DocumentCreateMeta) -> None:
    if meta.visibility == Visibility.DEPARTMENT and not meta.department_id:
        raise HTTPException(400, "A department must be selected for department-visibility documents.")
    if meta.department_id and not principal.is_admin:
        is_member = (
            await db.execute(
                select(UserDepartment).where(
                    UserDepartment.user_id == principal.user.id, UserDepartment.department_id == meta.department_id
                )
            )
        ).scalar_one_or_none()
        if not is_member:
            raise HTTPException(403, "You can only publish department documents to your own departments.")


async def _create_document_with_version(
    db: AsyncSession,
    principal: Principal,
    meta: DocumentCreateMeta,
    *,
    data: bytes,
    filename: str,
    mime_type: str,
    source_action: str,
    audit_metadata: dict,
) -> Document:
    document = Document(
        org_id=principal.user.org_id,
        title=meta.title,
        owner_id=principal.user.id,
        department_id=meta.department_id,
        visibility=meta.visibility,
        tags=meta.tags,
        review_date=meta.review_date,
    )
    db.add(document)
    await db.flush()

    storage_key = f"{principal.user.org_id}/{document.id}/v1/{filename}"
    try:
        get_storage_backend().save(storage_key, data)
    except StorageError as exc:
        raise HTTPException(503, f"Could not store the document: {exc}") from exc

    version = DocumentVersion(
        document_id=document.id,
        version_number=1,
        storage_key=storage_key,
        original_filename=filename,
        mime_type=mime_type,
        size_bytes=len(data),
        uploaded_by=principal.user.id,
        status=IngestionStatus.QUEUED,
    )
    db.add(version)
    await db.flush()
    document.current_version_id = version.id
    await db.flush()

    job = IngestionJob(org_id=principal.user.org_id, document_id=document.id, version_id=version.id)
    db.add(job)
    await db.flush()

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action=source_action,
        object_type="document", object_id=str(document.id), metadata=audit_metadata,
    )
    await db.commit()
    _enqueue_ingestion(str(job.id))
    return document


@router.post("", response_model=DocumentOut, status_code=201)
@limiter.limit("20/minute")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(...),
    department_id: str | None = Form(default=None),
    visibility: Visibility = Form(default=Visibility.ORG),
    tags: str = Form(default="[]"),
    review_date: str | None = Form(default=None),
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    try:
        meta = DocumentCreateMeta(
            title=title,
            department_id=uuid.UUID(department_id) if department_id else None,
            visibility=visibility,
            tags=json.loads(tags) if tags else [],
            review_date=review_date or None,
        )
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(400, f"Invalid document metadata: {exc}") from exc

    await _validate_meta(db, principal, meta)

    if file.content_type not in SUPPORTED_MIME_TYPES:
        raise HTTPException(
            415,
            f"Unsupported file type '{file.content_type}'. Supported: PDF, DOCX, TXT, Markdown, CSV.",
        )

    data = await file.read()
    if len(data) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(413, f"File exceeds the {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB upload limit.")
    if len(data) == 0:
        raise HTTPException(400, "Uploaded file is empty.")

    document = await _create_document_with_version(
        db, principal, meta,
        data=data, filename=file.filename or "upload", mime_type=file.content_type,
        source_action="document.uploaded", audit_metadata={"title": meta.title, "filename": file.filename},
    )
    return await serialize_document(db, document)


@router.post("/import-url", response_model=DocumentOut, status_code=201)
@limiter.limit("10/minute")
async def import_from_url(
    request: Request,
    payload: UrlImportRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    """Document-source integration (product spec section 13): imports a public web page as a
    knowledge document through the same parse → chunk → embed pipeline as an upload. See
    app/services/ingestion/url_import.py for the SSRF defenses on the fetch itself."""
    meta = DocumentCreateMeta(
        title=payload.title or payload.url,
        department_id=payload.department_id,
        visibility=payload.visibility,
        tags=payload.tags,
    )
    await _validate_meta(db, principal, meta)

    try:
        data, content_type, final_url = await fetch_url(payload.url)
    except UrlImportError as exc:
        raise HTTPException(422, str(exc)) from exc

    if content_type not in SUPPORTED_MIME_TYPES:
        raise HTTPException(415, f"The page's content type '{content_type}' is not supported for import.")
    if len(data) == 0:
        raise HTTPException(400, "The page returned no content.")

    if not payload.title:
        meta.title = final_url

    document = await _create_document_with_version(
        db, principal, meta,
        data=data, filename=final_url.split("/")[-1] or "imported-page.html", mime_type=content_type,
        source_action="document.imported_from_url", audit_metadata={"url": payload.url, "final_url": final_url},
    )
    return await serialize_document(db, document)


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    search: str | None = None,
    department_id: uuid.UUID | None = None,
    status_filter: IngestionStatus | None = None,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentOut]:
    stmt = select(Document).where(document_access_filter(principal)).where(Document.org_id == principal.user.org_id)
    if department_id:
        stmt = stmt.where(Document.department_id == department_id)
    if search:
        stmt = stmt.where(Document.title.ilike(f"%{search}%"))
    stmt = stmt.order_by(Document.created_at.desc())

    documents = (await db.execute(stmt)).scalars().all()
    out = [await serialize_document(db, d) for d in documents]
    if status_filter:
        out = [d for d in out if d.current_version and d.current_version.status == status_filter]
    return out


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> DocumentOut:
    document = await _get_accessible_document(db, principal, document_id)
    return await serialize_document(db, document)


@router.patch("/{document_id}", response_model=DocumentOut)
async def update_document_meta(
    document_id: uuid.UUID,
    payload: DocumentMetaUpdate,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    document = await _get_accessible_document(db, principal, document_id)
    await _can_edit(principal, document)

    if payload.title is not None:
        document.title = payload.title
    if payload.tags is not None:
        document.tags = payload.tags
    if payload.clear_review_date:
        document.review_date = None
    elif payload.review_date is not None:
        document.review_date = payload.review_date

    await record_event(
        db, org_id=principal.user.org_id, actor_user_id=principal.user.id, action="document.metadata_updated",
        object_type="document", object_id=str(document.id),
    )
    await db.commit()
    return await serialize_document(db, document)


@router.post("/{document_id}/retry", response_model=DocumentOut)
async def retry_ingestion(
    document_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> DocumentOut:
    document = await _get_accessible_document(db, principal, document_id)
    await _can_edit(principal, document)

    version = (
        (
            await db.execute(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == document.id)
                .order_by(DocumentVersion.version_number.desc())
            )
        )
        .scalars()
        .first()
    )
    if version is None or version.status != IngestionStatus.FAILED:
        raise HTTPException(409, "Only a failed version can be retried.")

    job = IngestionJob(org_id=principal.user.org_id, document_id=document.id, version_id=version.id)
    db.add(job)
    version.status = IngestionStatus.QUEUED
    version.error_message = None
    await db.flush()
    await record_event(
        db,
        org_id=principal.user.org_id,
        actor_user_id=principal.user.id,
        action="document.retry",
        object_type="document_version",
        object_id=str(version.id),
    )
    await db.commit()

    _enqueue_ingestion(str(job.id))
    return await serialize_document(db, document)


@router.post("/{document_id}/cancel", response_model=DocumentOut)
async def cancel_ingestion(
    document_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> DocumentOut:
    document = await _get_accessible_document(db, principal, document_id)
    await _can_edit(principal, document)

    version = (
        (
            await db.execute(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == document.id)
                .order_by(DocumentVersion.version_number.desc())
            )
        )
        .scalars()
        .first()
    )
    if version is None or version.status not in (IngestionStatus.QUEUED, IngestionStatus.PROCESSING):
        raise HTTPException(409, "Only a queued or processing version can be cancelled.")

    version.status = IngestionStatus.FAILED
    version.error_message = "Cancelled by user."

    job = (
        await db.execute(
            select(IngestionJob)
            .where(IngestionJob.version_id == version.id)
            .order_by(IngestionJob.created_at.desc())
        )
    ).scalars().first()
    if job:
        job.status = IngestionStatus.FAILED
        job.error_message = "Cancelled by user."
        if job.rq_job_id:
            try:
                get_ingestion_queue().fetch_job(job.rq_job_id).cancel()
            except Exception:
                pass

    await record_event(
        db,
        org_id=principal.user.org_id,
        actor_user_id=principal.user.id,
        action="document.cancelled",
        object_type="document_version",
        object_id=str(version.id),
    )
    await db.commit()
    return await serialize_document(db, document)


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> None:
    document = await _get_accessible_document(db, principal, document_id)
    if not (principal.is_admin or document.owner_id == principal.user.id):
        raise HTTPException(403, "You do not have permission to delete this document.")

    document.is_deleted = True
    await record_event(
        db,
        org_id=principal.user.org_id,
        actor_user_id=principal.user.id,
        action="document.deleted",
        object_type="document",
        object_id=str(document.id),
    )
    await db.commit()


@router.get("/{document_id}/preview")
async def preview_document(
    document_id: uuid.UUID, principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> dict:
    document = await _get_accessible_document(db, principal, document_id)
    if not document.current_version_id:
        raise HTTPException(409, "This document has not finished processing yet.")
    version = await db.get(DocumentVersion, document.current_version_id)
    if version is None or version.status != IngestionStatus.INDEXED:
        raise HTTPException(409, "This document has not finished processing yet.")

    from app.models.document import DocumentChunk

    chunks = (
        (
            await db.execute(
                select(DocumentChunk)
                .where(DocumentChunk.version_id == version.id)
                .order_by(DocumentChunk.chunk_index)
            )
        )
        .scalars()
        .all()
    )
    return {
        "document_id": str(document.id),
        "version_id": str(version.id),
        "version_number": version.version_number,
        "title": document.title,
        "chunks": [
            {"chunk_id": str(c.id), "content": c.content, "heading_path": c.heading_path, "chunk_index": c.chunk_index}
            for c in chunks
        ],
    }


async def _get_accessible_document(db: AsyncSession, principal: Principal, document_id: uuid.UUID) -> Document:
    stmt = select(Document).where(
        Document.id == document_id, Document.org_id == principal.user.org_id, document_access_filter(principal)
    )
    document = (await db.execute(stmt)).scalar_one_or_none()
    if document is None:
        raise HTTPException(404, "Document not found.")
    return document
