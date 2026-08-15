"""In-process background job runner for local development (no Redis/Celery).

Jobs run as asyncio background tasks in the API process. Progress is tracked
in the database, so the UI reflects real state. Clearly NOT distributed — use
the Celery runner in production.
"""
from __future__ import annotations

import asyncio
import logging

from app.queue.base import JobRunner

log = logging.getLogger(__name__)


class ThreadPoolRunner(JobRunner):
    def __init__(self) -> None:
        self._tasks: set[asyncio.Task] = set()

    async def submit(self, job_id: str, job_type: str) -> None:
        loop = asyncio.get_running_loop()
        task = loop.create_task(self._run(job_id, job_type))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        log.info("Background job submitted (threadpool): %s (%s)", job_id, job_type)

    async def _run(self, job_id: str, job_type: str) -> None:
        from app.database import SessionLocal
        from app.models.job import ProcessingJob
        from app.storage.s3 import get_storage

        try:
            async with SessionLocal() as db:
                job = await db.get(ProcessingJob, job_id)
                if job is None:
                    log.error("Job %s not found in threadpool runner", job_id)
                    return
                if job_type == "PROCESS":
                    from app.processing.pipeline import run_processing_job

                    await run_processing_job(db, job, get_storage())
                elif job_type == "IMPORT":
                    from app.services.dataset_service import run_import_job

                    await run_import_job(db, job, get_storage())
                await db.commit()
        except Exception:  # noqa: BLE001
            log.exception("Threadpool job %s failed", job_id)

    def supports_background(self) -> bool:
        return True


_runner: ThreadPoolRunner | None = None


def get_runner() -> JobRunner:
    global _runner
    if _runner is None:
        from app.config import settings

        if settings.job_runner == "celery":
            from app.queue.celery_app import CeleryRunner

            _runner = CeleryRunner()
        else:
            _runner = ThreadPoolRunner()
    return _runner
