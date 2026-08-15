"""Celery task definitions. These run in the worker process."""
from __future__ import annotations

import asyncio
import logging

from app.queue.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="dataqualify.process_job", bind=True, max_retries=3, default_retry_delay=10)
def process_job_task(self, job_id: str, job_type: str = "PROCESS") -> str:
    """Entry point executed by a Celery worker."""
    try:
        _run_async_job(job_id, job_type)
        return f"job:{job_id}:done"
    except Exception as exc:  # noqa: BLE001
        log.exception("Celery task failed for job %s", job_id)
        raise self.retry(exc=exc, countdown=10) from exc


def _run_async_job(job_id: str, job_type: str) -> None:
    from app.database import SessionLocal
    from app.models.job import ProcessingJob
    from app.storage.s3 import get_storage

    async def _run() -> None:
        async with SessionLocal() as db:
            job = await db.get(ProcessingJob, job_id)
            if job is None:
                log.error("Job %s not found", job_id)
                return
            if job_type == "PROCESS":
                from app.processing.pipeline import run_processing_job

                await run_processing_job(db, job, get_storage())
            elif job_type == "IMPORT":
                from app.services.dataset_service import run_import_job

                await run_import_job(db, job, get_storage())
            await db.commit()

    asyncio.run(_run())
