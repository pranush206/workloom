import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.models.audit import AuditEvent
from app.models.document import Document, DocumentChunk, DocumentVersion, IngestionJob
from app.models.enums import IngestionStatus
from app.services.ai.base import ProviderError
from app.services.ai.factory import get_embedding_provider
from app.services.ingestion.chunking import chunk_text
from app.services.ingestion.parsers import ParseError, extract_text
from app.services.storage.base import StorageError
from app.services.storage.factory import get_storage_backend
from app.worker_db import get_worker_session

log = logging.getLogger("workloom.ingest")

EMBED_BATCH_SIZE = 16


def process_document_version(job_id: str) -> None:
    """RQ entrypoint. Synchronous by design (see app/worker_db.py); the AI provider call is async,
    so it's run to completion with asyncio.run() inside this single job.
    """
    session = get_worker_session()
    try:
        job = session.get(IngestionJob, job_id)
        if job is None:
            log.error("Ingestion job %s not found", job_id)
            return

        version = session.get(DocumentVersion, job.version_id)
        document = session.get(Document, job.document_id)
        if version is None or document is None:
            job.status = IngestionStatus.FAILED
            job.error_message = "Document or version no longer exists."
            job.finished_at = datetime.now(timezone.utc)
            session.commit()
            return

        job.attempts += 1
        job.status = IngestionStatus.PROCESSING
        job.started_at = datetime.now(timezone.utc)
        version.status = IngestionStatus.PROCESSING
        session.commit()

        try:
            _run(session, document, version)
        except ParseError as exc:
            # Permanent: the file itself is the problem, retrying changes nothing.
            _mark_failed(session, job, document, version, str(exc), permanent=True)
            return
        except (StorageError, ProviderError) as exc:
            # Transient: a dependency (storage, embedding provider) was unavailable. Let RQ's
            # configured retry policy re-run the job; only give up once attempts are exhausted.
            retryable = job.attempts < job.max_attempts
            _mark_failed(session, job, document, version, str(exc), permanent=not retryable)
            if retryable:
                raise
            return
        except Exception as exc:  # unexpected — still a controlled failure, not a crash loop
            log.exception("Unexpected ingestion failure for version %s", version.id)
            _mark_failed(session, job, document, version, f"Unexpected error: {exc}", permanent=True)
            return

        job.status = IngestionStatus.INDEXED
        job.finished_at = datetime.now(timezone.utc)
        version.status = IngestionStatus.INDEXED
        version.indexed_at = datetime.now(timezone.utc)
        session.add(
            AuditEvent(
                org_id=document.org_id,
                actor_user_id=None,
                action="document.indexed",
                object_type="document_version",
                object_id=str(version.id),
                outcome="success",
                event_metadata={"document_id": str(document.id), "chunks": version.extracted_text_chars},
            )
        )
        session.commit()
    finally:
        session.close()


def _run(session, document: Document, version: DocumentVersion) -> None:
    storage = get_storage_backend()
    data = storage.read(version.storage_key)

    text = extract_text(data, version.mime_type)
    version.extracted_text_chars = len(text)

    chunks = chunk_text(text)
    if not chunks:
        raise ParseError("No usable text chunks were produced from this document.")

    provider = get_embedding_provider()
    embeddings: list[list[float]] = []
    for start in range(0, len(chunks), EMBED_BATCH_SIZE):
        batch = chunks[start : start + EMBED_BATCH_SIZE]
        batch_embeddings = asyncio.run(provider.embed([c.content for c in batch]))
        embeddings.extend(batch_embeddings)

    # Replace any previous chunks for this version (retry safety / idempotency).
    session.query(DocumentChunk).filter(DocumentChunk.version_id == version.id).delete()

    for index, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
        session.add(
            DocumentChunk(
                document_id=document.id,
                version_id=version.id,
                chunk_index=index,
                content=chunk.content,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                heading_path=chunk.heading_path,
                embedding=embedding,
                embedding_model=f"{provider.name}:{getattr(provider, 'model', '')}",
            )
        )

    # document.current_version_id is set at upload time (see api/routes/documents.py) so the UI can
    # always show the latest version's processing status, even before indexing finishes.
    session.flush()


def _mark_failed(
    session, job: IngestionJob, document: Document, version: DocumentVersion, message: str, *, permanent: bool
) -> None:
    job.error_message = message
    version.error_message = message
    if permanent:
        job.status = IngestionStatus.FAILED
        version.status = IngestionStatus.FAILED
        job.finished_at = datetime.now(timezone.utc)
    else:
        job.status = IngestionStatus.QUEUED
        version.status = IngestionStatus.QUEUED
    session.add(
        AuditEvent(
            org_id=document.org_id,
            actor_user_id=None,
            action="document.ingestion_failed",
            object_type="document_version",
            object_id=str(version.id),
            outcome="error",
            event_metadata={"error": message, "attempt": job.attempts},
        )
    )
    session.commit()
