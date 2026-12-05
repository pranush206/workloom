"""Run once when the worker process starts. If a previous worker was killed mid-job (OOM, crash,
container restart), its IngestionJob/DocumentVersion rows are left stuck in PROCESSING with no RQ
job actually tracking them — "queued forever" with no way to recover. Since only one worker process
owns this queue's in-flight job at a time, any row still PROCESSING at startup is necessarily
orphaned from a previous run and is safe to requeue.
"""

import logging

from sqlalchemy import select

from app.core.queue import get_ingestion_queue
from app.models.document import DocumentVersion, IngestionJob
from app.models.enums import IngestionStatus
from app.worker_db import get_worker_session

log = logging.getLogger("workloom.reconcile")


def reconcile_orphaned_jobs() -> int:
    session = get_worker_session()
    requeued = 0
    try:
        orphaned = (
            session.execute(select(IngestionJob).where(IngestionJob.status == IngestionStatus.PROCESSING))
            .scalars()
            .all()
        )
        for job in orphaned:
            version = session.get(DocumentVersion, job.version_id)
            if job.attempts >= job.max_attempts:
                job.status = IngestionStatus.FAILED
                job.error_message = "Worker was interrupted and the retry budget was already used."
                if version:
                    version.status = IngestionStatus.FAILED
                    version.error_message = job.error_message
                continue

            job.status = IngestionStatus.QUEUED
            job.error_message = "Requeued after an interrupted worker (crash or restart)."
            if version:
                version.status = IngestionStatus.QUEUED
                version.error_message = job.error_message
            session.flush()

            get_ingestion_queue().enqueue(
                "app.jobs.ingest.process_document_version",
                str(job.id),
                job_timeout=600,
            )
            requeued += 1
            log.warning("Requeued orphaned ingestion job %s after worker restart", job.id)

        session.commit()
    finally:
        session.close()
    return requeued


if __name__ == "__main__":
    count = reconcile_orphaned_jobs()
    print(f"Reconciled {count} orphaned ingestion job(s).")
