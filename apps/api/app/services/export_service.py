"""Export service — asynchronous CSV/XLSX/JSON/JSONL generation of records."""
from __future__ import annotations

import csv
import io
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import openpyxl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, ValidationFailedError
from app.models.dataset import Record, RecordDecision
from app.models.enums import ExportStatus
from app.models.job import Export

log = logging.getLogger(__name__)

ALLOWED_EXPORT_FORMATS = ("csv", "xlsx", "json", "jsonl")


async def get_export(db: AsyncSession, organization_id: uuid.UUID, export_id: uuid.UUID) -> Export:
    export = await db.get(Export, export_id)
    if not export or export.organization_id != organization_id:
        raise NotFoundError("Export not found.")
    return export


async def list_exports(
    db: AsyncSession, organization_id: uuid.UUID, project_id: uuid.UUID
) -> list[Export]:
    result = await db.execute(
        select(Export)
        .where(Export.organization_id == organization_id, Export.project_id == project_id)
        .order_by(Export.created_at.desc())
    )
    return list(result.scalars().all())


async def create_export(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    user_id: uuid.UUID,
    file_format: str,
    filters: dict[str, Any] | None = None,
) -> Export:
    if file_format not in ALLOWED_EXPORT_FORMATS:
        raise ValidationFailedError(f"Unsupported export format: {file_format}")
    export = Export(
        organization_id=organization_id,
        project_id=project_id,
        dataset_id=dataset_id,
        file_format=file_format,
        status=ExportStatus.QUEUED.value,
        filters=filters or {},
        created_by=user_id,
    )
    db.add(export)
    await db.flush()
    return export


async def run_export_job(db: AsyncSession, export: Export, storage) -> None:
    export.status = ExportStatus.GENERATING.value
    await db.flush()

    decision_filter = export.filters.get("decision")
    query = (
        select(Record)
        .where(
            Record.organization_id == export.organization_id,
            Record.dataset_id == export.dataset_id,
        )
        .order_by(Record.row_number)
    )
    if decision_filter:
        decision_records = (
            await db.execute(
                select(RecordDecision.record_id).where(RecordDecision.decision == decision_filter)
            )
        ).scalars().all()
        if decision_records:
            query = query.where(Record.id.in_(decision_records))

    rows = (await db.execute(query)).scalars().all()

    # Build export rows: original + decision columns
    decisions = {}
    if rows:
        ids = [r.id for r in rows]
        dec_result = await db.execute(select(RecordDecision).where(RecordDecision.record_id.in_(ids)))
        decisions = {d.record_id: d for d in dec_result.scalars().all()}

    header: list | None = None
    export_rows: list = []
    for r in rows:
        original = r.original_data or {}
        d = decisions.get(r.id)
        if header is None:
            header = list(original.keys()) + ["dq_decision", "dq_decision_reason", "dq_confidence", "dq_row_number"]
        row = {**original}
        row["dq_decision"] = d.decision if d else "PENDING"
        row["dq_decision_reason"] = d.decision_reason if d else ""
        row["dq_confidence"] = d.confidence if d else 0.0
        row["dq_row_number"] = r.row_number
        export_rows.append(row)

    buf = io.BytesIO()
    if export.file_format == "csv":
        _write_csv(buf, header, export_rows)
    elif export.file_format == "xlsx":
        _write_xlsx(buf, header, export_rows)
    elif export.file_format == "json":
        buf.write(json.dumps(export_rows, default=str).encode("utf-8"))
    elif export.file_format == "jsonl":
        for row in export_rows:
            buf.write((json.dumps(row, default=str) + "\n").encode("utf-8"))

    buf.seek(0)
    key = (
        f"exports/{export.organization_id}/{export.project_id}/"
        f"{export.id}.{export.file_format}"
    )
    await storage.put(key, buf, content_type=_content_type(export.file_format))

    export.storage_key = key
    export.row_count = len(export_rows)
    export.status = ExportStatus.COMPLETED.value
    export.completed_at = datetime.now(UTC)
    await db.flush()


def _write_csv(buf: io.BytesIO, header: list, rows: list) -> None:
    text = io.TextIOWrapper(buf, encoding="utf-8", newline="")
    writer = csv.DictWriter(text, fieldnames=header, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: (v if v is not None else "") for k, v in row.items()})
    text.detach()
    buf.seek(0)


def _write_xlsx(buf: io.BytesIO, header: list, rows: list) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header)
    for row in rows:
        ws.append([row.get(h, "") for h in header])
    wb.save(buf)


def _content_type(fmt: str) -> str:
    return {
        "csv": "text/csv",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "json": "application/json",
        "jsonl": "application/x-ndjson",
    }.get(fmt, "application/octet-stream")


async def export_download_url(export: Export, storage) -> str:
    if export.status != ExportStatus.COMPLETED.value or not export.storage_key:
        raise NotFoundError("Export is not ready.")
    return storage.signed_url(export.storage_key)
