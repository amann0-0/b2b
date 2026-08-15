"""Dataset upload/import/query routes."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.config import settings
from app.core.errors import ValidationFailedError
from app.database import get_session
from app.models.enums import JobStatus
from app.schemas import DatasetOut, ImportJobResponse
from app.services import dataset_service
from app.storage.s3 import get_storage

router = APIRouter(prefix="/datasets", tags=["datasets"])


def _to_out(d) -> DatasetOut:
    return DatasetOut(
        id=str(d.id),
        project_id=str(d.project_id),
        name=d.name,
        filename=d.filename,
        file_format=d.file_format,
        size_bytes=d.size_bytes,
        row_count=d.row_count,
        columns=d.columns,
        column_mappings=d.column_mappings,
        status=d.status,
        error_message=d.error_message,
        created_at=d.created_at.isoformat() if d.created_at else "",
    )


@router.post("/upload", response_model=DatasetOut, status_code=201)
async def upload_dataset(
    project_id: str = Form(...),
    name: str = Form(""),
    file: UploadFile = File(...),
    ctx=Depends(require_permission("dataset:create")),
    db: AsyncSession = Depends(get_session),
):
    from app.services.import_service import detect_format

    try:
        detect_format(file.filename or "")
    except ValueError as exc:
        raise ValidationFailedError(str(exc)) from exc

    size = 0
    data = await file.read()
    size = len(data)
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if size > max_bytes:
        raise ValidationFailedError(
            f"File exceeds maximum upload size of {settings.max_upload_size_mb} MB."
        )
    if not data:
        raise ValidationFailedError("Empty file uploaded.")

    key = f"datasets/{ctx.organization.id}/{uuid.uuid4().hex}/{file.filename}"
    import io

    try:
        await get_storage().put(key, io.BytesIO(data), content_type=file.content_type)
    except ValueError as exc:
        raise ValidationFailedError(str(exc)) from exc

    dataset = await dataset_service.create_dataset_upload(
        db,
        organization_id=ctx.organization.id,
        project_id=project_id,
        user_id=ctx.user.id,
        name=name or file.filename,
        filename=file.filename,
        size_bytes=size,
        storage_key=key,
    )
    await db.commit()

    # Start import job
    job = await dataset_service.create_import_job(
        db,
        organization_id=ctx.organization.id,
        project_id=project_id,
        dataset_id=dataset.id,
        user_id=ctx.user.id,
    )
    await db.commit()
    from app.queue.threadpool import get_runner

    await get_runner().submit(str(job.id), "IMPORT")

    dataset = await dataset_service.get_dataset(db, ctx.organization.id, dataset.id)
    return _to_out(dataset)


@router.get("", response_model=list[DatasetOut])
async def list_datasets(
    project_id: str | None = None,
    ctx=Depends(require_permission("dataset:view")),
    db: AsyncSession = Depends(get_session),
):
    datasets = await dataset_service.list_datasets(
        db, ctx.organization.id, project_id=project_id
    )
    return [_to_out(d) for d in datasets]


@router.get("/{dataset_id}", response_model=DatasetOut)
async def get_dataset(
    dataset_id: str,
    ctx=Depends(require_permission("dataset:view")),
    db: AsyncSession = Depends(get_session),
):
    dataset = await dataset_service.get_dataset(db, ctx.organization.id, dataset_id)
    return _to_out(dataset)


@router.post("/{dataset_id}/import", response_model=ImportJobResponse)
async def start_import(
    dataset_id: str,
    ctx=Depends(require_permission("dataset:manage")),
    db: AsyncSession = Depends(get_session),
):
    dataset = await dataset_service.get_dataset(db, ctx.organization.id, dataset_id)
    job = await dataset_service.create_import_job(
        db,
        organization_id=ctx.organization.id,
        project_id=dataset.project_id,
        dataset_id=dataset.id,
        user_id=ctx.user.id,
    )
    await db.commit()
    from app.queue.threadpool import get_runner

    await get_runner().submit(str(job.id), "IMPORT")
    return ImportJobResponse(job_id=str(job.id), status=JobStatus.QUEUED.value)


@router.delete("/{dataset_id}", status_code=204)
async def delete_dataset(
    dataset_id: str,
    ctx=Depends(require_permission("dataset:manage")),
    db: AsyncSession = Depends(get_session),
):
    await dataset_service.delete_dataset(
        db,
        organization_id=ctx.organization.id,
        dataset_id=dataset_id,
        user_id=ctx.user.id,
        storage=get_storage(),
    )
    await db.commit()
