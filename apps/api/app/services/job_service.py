"""Job service — create and manage background jobs."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.models.dataset import Dataset
from app.models.enums import JobStatus, RecordStatus
from app.models.job import ProcessingJob


async def get_job(db: AsyncSession, organization_id: uuid.UUID, job_id: uuid.UUID) -> ProcessingJob:
    job = await db.get(ProcessingJob, job_id)
    if not job or job.organization_id != organization_id:
        raise NotFoundError("Job not found.")
    return job


async def list_jobs(
    db: AsyncSession, organization_id: uuid.UUID, project_id: uuid.UUID | None = None
) -> list[ProcessingJob]:
    query = select(ProcessingJob).where(ProcessingJob.organization_id == organization_id)
    if project_id:
        query = query.where(ProcessingJob.project_id == project_id)
    query = query.order_by(ProcessingJob.created_at.desc())
    result = await db.execute(query)
    return list(result.scalars().all())


async def create_processing_job(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    user_id: uuid.UUID,
) -> ProcessingJob:
    dataset = await db.get(Dataset, dataset_id)
    if not dataset or dataset.organization_id != organization_id:
        raise NotFoundError("Dataset not found.")

    running = (
        await db.execute(
            select(ProcessingJob.id).where(
                ProcessingJob.dataset_id == dataset_id,
                ProcessingJob.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
            )
        )
    ).first()
    if running:
        raise ConflictError("A processing job is already running for this dataset.")

    job = ProcessingJob(
        organization_id=organization_id,
        project_id=project_id,
        dataset_id=dataset_id,
        job_type="PROCESS",
        status=JobStatus.QUEUED.value,
        total_rows=dataset.row_count,
        created_by=user_id,
    )
    db.add(job)
    await db.flush()
    dataset.status = "PROCESSING"
    return job


async def cancel_job(db: AsyncSession, organization_id: uuid.UUID, job_id: uuid.UUID) -> ProcessingJob:
    job = await get_job(db, organization_id, job_id)
    if job.status in (JobStatus.COMPLETED.value, JobStatus.CANCELLED.value, JobStatus.FAILED.value):
        raise ConflictError("Job can no longer be cancelled.")
    job.cancelled = True
    await db.flush()
    return job


async def retry_job(db: AsyncSession, organization_id: uuid.UUID, job_id: uuid.UUID) -> ProcessingJob:
    """Reset failed jobs so the runner can re-run them (resumable processing)."""
    job = await get_job(db, organization_id, job_id)
    if job.status not in (JobStatus.FAILED.value, JobStatus.CANCELLED.value):
        raise ConflictError("Only failed or cancelled jobs can be retried.")
    job.status = JobStatus.QUEUED.value
    job.cancelled = False
    job.error_message = None
    job.completed_at = None
    job.started_at = None
    job.progress_percent = 0.0
    job.processed_rows = 0
    # reset records that errored/skipped back to pending
    if job.dataset_id:
        from app.models.dataset import Record

        await db.execute(
            Record.__table__.update()
            .where(
                Record.dataset_id == job.dataset_id,
                Record.status.in_([RecordStatus.ERROR.value, RecordStatus.SKIPPED.value]),
            )
            .values(status=RecordStatus.PENDING.value, error_message=None)
        )
    await db.flush()
    return job


def job_to_dict(job: ProcessingJob) -> dict:
    return {
        "id": str(job.id),
        "project_id": str(job.project_id),
        "dataset_id": str(job.dataset_id) if job.dataset_id else None,
        "job_type": job.job_type,
        "status": job.status,
        "progress_percent": job.progress_percent,
        "total_rows": job.total_rows,
        "processed_rows": job.processed_rows,
        "qualified_count": job.qualified_count,
        "rejected_count": job.rejected_count,
        "review_count": job.review_count,
        "error_count": job.error_count,
        "error_message": job.error_message,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }
