"""Celery configuration and job runner for production deployments."""
from __future__ import annotations

import logging

from celery import Celery

from app.config import settings

log = logging.getLogger(__name__)

celery_app = Celery(
    "dataqualify",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.queue.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=60 * 60,
    task_soft_time_limit=55 * 60,
)


class CeleryRunner:
    """JobRunner that enqueues work on the Celery broker."""

    async def submit(self, job_id: str, job_type: str) -> None:
        from app.queue.tasks import process_job_task

        process_job_task.delay(str(job_id), job_type)
        log.info("Celery job enqueued: %s (%s)", job_id, job_type)

    def supports_background(self) -> bool:
        return True
