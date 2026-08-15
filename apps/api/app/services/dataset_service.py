"""Dataset service: uploads (streamed), imports, and tenant-scoped queries."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.errors import NotFoundError, ValidationFailedError
from app.models.dataset import Dataset, DatasetColumn, Record
from app.models.enums import DatasetStatus, JobStatus, RecordStatus
from app.models.job import ProcessingJob
from app.services.import_service import detect_columns, detect_format, iter_rows

log = logging.getLogger(__name__)

MAX_RECORDS_DEFAULT = 1000000


async def get_dataset(
    db: AsyncSession, organization_id: uuid.UUID, dataset_id: uuid.UUID
) -> Dataset:
    dataset = await db.get(Dataset, dataset_id)
    if not dataset or dataset.organization_id != organization_id:
        raise NotFoundError("Dataset not found.")
    return dataset


async def list_datasets(
    db: AsyncSession, organization_id: uuid.UUID, project_id: uuid.UUID | None = None
) -> list[Dataset]:
    query = select(Dataset).where(Dataset.organization_id == organization_id)
    if project_id:
        query = query.where(Dataset.project_id == project_id)
    query = query.order_by(Dataset.created_at.desc())
    result = await db.execute(query)
    return list(result.scalars().all())


async def create_dataset_upload(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str,
    filename: str,
    size_bytes: int,
    storage_key: str,
) -> Dataset:
    file_format = detect_format(filename)
    if file_format not in ("csv", "xlsx", "json", "jsonl"):
        raise ValidationFailedError(f"Unsupported file format: {filename}")
    dataset = Dataset(
        organization_id=organization_id,
        project_id=project_id,
        name=name,
        filename=filename,
        file_format=file_format,
        size_bytes=size_bytes,
        storage_key=storage_key,
        status=DatasetStatus.UPLOADING.value,
        created_by=user_id,
    )
    db.add(dataset)
    await db.flush()
    await record_audit(
        db,
        action="dataset.uploaded",
        resource_type="dataset",
        organization_id=organization_id,
        user_id=user_id,
        resource_id=str(dataset.id),
        details={"filename": filename, "size_bytes": size_bytes},
    )
    return dataset


async def create_import_job(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    user_id: uuid.UUID,
) -> ProcessingJob:
    job = ProcessingJob(
        organization_id=organization_id,
        project_id=project_id,
        dataset_id=dataset_id,
        job_type="IMPORT",
        status=JobStatus.QUEUED.value,
        created_by=user_id,
    )
    db.add(job)
    await db.flush()
    return job


async def run_import_job(db: AsyncSession, job: ProcessingJob, storage) -> None:
    """Stream the uploaded file into the records table in batches."""

    def _next_batch(gen) -> list[dict[str, Any]] | None:
        # StopIteration cannot cross asyncio.to_thread; use a sentinel instead.
        try:
            return next(gen)
        except StopIteration:
            return None

    from app.models.dataset import Dataset

    job.status = JobStatus.RUNNING.value
    job.started_at = datetime.now(UTC)
    await db.flush()

    dataset = await db.get(Dataset, job.dataset_id)
    if not dataset:
        job.status = JobStatus.FAILED.value
        job.error_message = "Dataset not found."
        await db.flush()
        return

    fileobj = await storage.open(dataset.storage_key)
    try:
        gen = iter_rows(dataset.file_format, fileobj)
        total = 0
        columns_detected: list[dict[str, Any]] = []
        while True:
            if job.cancelled:
                job.status = JobStatus.CANCELLED.value
                job.completed_at = datetime.now(UTC)
                await db.flush()
                return
            try:
                batch = await asyncio.to_thread(_next_batch, gen)
            except Exception as exc:  # noqa: BLE001
                job.status = JobStatus.FAILED.value
                job.error_message = f"{type(exc).__name__}: {exc}"
                dataset.status = DatasetStatus.FAILED.value
                dataset.error_message = str(exc)[:2000]
                job.completed_at = datetime.now(UTC)
                await db.flush()
                return
            if batch is None:
                break
            if not batch:
                continue
            if not columns_detected:
                columns_detected = detect_columns(batch)
                dataset.columns = columns_detected
                dataset.column_mappings = {c["name"]: c["name"] for c in columns_detected}
                for idx, col in enumerate(columns_detected):
                    db.add(
                        DatasetColumn(
                            dataset_id=dataset.id,
                            name=col["name"],
                            source_name=col["name"],
                            index=idx,
                            data_type=col["data_type"],
                        )
                    )
            records = [
                Record(
                    organization_id=dataset.organization_id,
                    dataset_id=dataset.id,
                    project_id=dataset.project_id,
                    row_number=total + i + 1,
                    original_data=row,
                    normalized_data={},
                    status=RecordStatus.PENDING.value,
                )
                for i, row in enumerate(batch)
            ]
            db.add_all(records)
            total += len(batch)
            job.processed_rows = total
            job.total_rows = total
            await db.flush()
            if total % 5000 == 0:
                log.info("Imported %s rows into dataset %s", total, dataset.id)

        dataset.row_count = total
        dataset.status = DatasetStatus.READY.value
        dataset.schema_valid = True
        job.status = JobStatus.COMPLETED.value
        job.progress_percent = 100.0
        job.processed_rows = total
        job.total_rows = total
        job.completed_at = datetime.now(UTC)
        await db.flush()
    except Exception as exc:  # noqa: BLE001
        log.exception("Import job %s failed", job.id)
        job.status = JobStatus.FAILED.value
        job.error_message = f"{type(exc).__name__}: {exc}"
        dataset.status = DatasetStatus.FAILED.value
        dataset.error_message = str(exc)[:2000]
        job.completed_at = datetime.now(UTC)
        await db.flush()
    finally:
        with contextlib.suppress(Exception):
            fileobj.close()


async def delete_dataset(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    dataset_id: uuid.UUID,
    user_id: uuid.UUID,
    storage,
) -> None:
    dataset = await get_dataset(db, organization_id, dataset_id)
    await record_audit(
        db,
        action="dataset.delete",
        resource_type="dataset",
        organization_id=organization_id,
        user_id=user_id,
        resource_id=str(dataset.id),
    )
    await storage.delete(dataset.storage_key)
    await db.delete(dataset)
    await db.flush()
