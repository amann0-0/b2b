"""Job routes — start processing, monitor, cancel, retry."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.core.errors import NotFoundError
from app.database import get_session
from app.models.dataset import Dataset
from app.schemas import JobOut, StartProcessingRequest
from app.services import job_service

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=list[JobOut])
async def list_jobs(
    project_id: str | None = None,
    ctx=Depends(require_permission("job:view")),
    db: AsyncSession = Depends(get_session),
):
    jobs = await job_service.list_jobs(db, ctx.organization.id, project_id=project_id)
    return [job_service.job_to_dict(j) for j in jobs]


@router.get("/{job_id}", response_model=JobOut)
async def get_job(
    job_id: str,
    ctx=Depends(require_permission("job:view")),
    db: AsyncSession = Depends(get_session),
):
    job = await job_service.get_job(db, ctx.organization.id, job_id)
    return job_service.job_to_dict(job)


@router.post("", response_model=JobOut, status_code=201)
async def start_processing(
    body: StartProcessingRequest,
    ctx=Depends(require_permission("job:manage")),
    db: AsyncSession = Depends(get_session),
):
    dataset = await db.get(Dataset, body.dataset_id)
    if not dataset or dataset.organization_id != ctx.organization.id:
        raise NotFoundError("Dataset not found.")
    if dataset.row_count == 0:
        from app.core.errors import ValidationFailedError

        raise ValidationFailedError("Dataset has no rows. Wait for import to finish.")
    job = await job_service.create_processing_job(
        db,
        organization_id=ctx.organization.id,
        project_id=dataset.project_id,
        dataset_id=dataset.id,
        user_id=ctx.user.id,
    )
    await db.commit()
    from app.queue.threadpool import get_runner

    await get_runner().submit(str(job.id), "PROCESS")
    job = await job_service.get_job(db, ctx.organization.id, job.id)
    return job_service.job_to_dict(job)


@router.post("/{job_id}/cancel", response_model=JobOut)
async def cancel_job(
    job_id: str,
    ctx=Depends(require_permission("job:manage")),
    db: AsyncSession = Depends(get_session),
):
    job = await job_service.cancel_job(db, ctx.organization.id, job_id)
    await db.commit()
    return job_service.job_to_dict(job)


@router.post("/{job_id}/retry", response_model=JobOut)
async def retry_job(
    job_id: str,
    ctx=Depends(require_permission("job:manage")),
    db: AsyncSession = Depends(get_session),
):
    job = await job_service.retry_job(db, ctx.organization.id, job_id)
    await db.commit()
    from app.queue.threadpool import get_runner

    await get_runner().submit(str(job.id), "PROCESS")
    return job_service.job_to_dict(job)
