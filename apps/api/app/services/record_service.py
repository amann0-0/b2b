"""Record query service with server-side pagination/filtering/sorting."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models.dataset import Record, RecordDecision


def _sort_order(field: str) -> Any:
    from sqlalchemy import asc, desc

    if field.startswith("-"):
        return desc(field[1:])
    return asc(field)


async def query_records(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    dataset_id: uuid.UUID,
    project_id: uuid.UUID,
    page: int = 1,
    page_size: int = 50,
    status: str | None = None,
    decision: str | None = None,
    search: str | None = None,
    sort: str = "row_number",
    duplicate_only: bool = False,
) -> dict[str, Any]:
    base = select(Record).where(
        Record.organization_id == organization_id,
        Record.dataset_id == dataset_id,
        Record.project_id == project_id,
    )
    count_q = select(func.count(Record.id)).where(
        Record.organization_id == organization_id,
        Record.dataset_id == dataset_id,
        Record.project_id == project_id,
    )

    filters = []
    if status:
        filters.append(Record.status == status)
    if duplicate_only:
        filters.append(Record.duplicate_of_id.isnot(None))
    if search:
        # search across original_data JSON (text match on stringified values)
        like = f"%{search}%"
        filters.append(Record.original_data.cast(str).ilike(like))

    for f in filters:
        base = base.where(f)
        count_q = count_q.where(f)

    total = (await db.execute(count_q)).scalar_one()

    # sort mapping to safe columns
    sort_col = {"row_number": Record.row_number, "created_at": Record.created_at}.get(
        sort.lstrip("-"), Record.row_number
    )
    order = sort_col.asc() if not sort.startswith("-") else sort_col.desc()
    rows = (
        await db.execute(
            base.order_by(order).offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()

    decisions = {}
    if rows:
        ids = [r.id for r in rows]
        dec_result = await db.execute(
            select(RecordDecision).where(RecordDecision.record_id.in_(ids))
        )
        decisions = {d.record_id: d for d in dec_result.scalars().all()}

    items: list[dict[str, Any]] = []
    for r in rows:
        d = decisions.get(r.id)
        items.append(
            {
                "id": str(r.id),
                "row_number": r.row_number,
                "original_data": r.original_data,
                "normalized_data": r.normalized_data,
                "status": r.status,
                "duplicate_of": str(r.duplicate_of_id) if r.duplicate_of_id else None,
                "duplicate_reason": r.duplicate_reason,
                "decision": d.decision if d else None,
                "decision_reason": d.decision_reason if d else None,
                "confidence": d.confidence if d else None,
                "failed_rules": d.failed_rules if d else [],
                "passed_rules": d.passed_rules if d else [],
                "evidence": d.evidence if d else {},
            }
        )

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    }


async def get_record_detail(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    dataset_id: uuid.UUID,
    record_id: uuid.UUID,
) -> dict[str, Any]:
    record = await db.get(Record, record_id)
    if not record or record.organization_id != organization_id or record.dataset_id != dataset_id:
        raise NotFoundError("Record not found.")
    d = (
        await db.execute(select(RecordDecision).where(RecordDecision.record_id == record.id))
    ).scalar_one_or_none()
    return {
        "id": str(record.id),
        "row_number": record.row_number,
        "original_data": record.original_data,
        "normalized_data": record.normalized_data,
        "status": record.status,
        "duplicate_of": str(record.duplicate_of_id) if record.duplicate_of_id else None,
        "duplicate_reason": record.duplicate_reason,
        "decision": {
            "decision": d.decision,
            "decision_reason": d.decision_reason,
            "failed_rules": d.failed_rules,
            "passed_rules": d.passed_rules,
            "evidence": d.evidence,
            "confidence": d.confidence,
            "processing_version": d.processing_version,
            "ai_model": d.ai_model,
        }
        if d
        else None,
    }


async def decision_summary(
    db: AsyncSession, *, organization_id: uuid.UUID, dataset_id: uuid.UUID
) -> dict[str, int]:
    row = (
        await db.execute(
            select(
                Record.status,
                RecordDecision.decision,
                func.count(Record.id),
            )
            .select_from(Record)
            .outerjoin(RecordDecision, RecordDecision.record_id == Record.id)
            .where(
                Record.organization_id == organization_id,
                Record.dataset_id == dataset_id,
            )
            .group_by(Record.status, RecordDecision.decision)
        )
    ).all()
    summary = {"total": 0, "processed": 0, "qualified": 0, "rejected": 0, "review": 0, "error": 0}
    for status, decision, count in row:
        summary["total"] += count
        if status == "PROCESSED":
            summary["processed"] += count
        if status == "ERROR":
            summary["error"] += count
        if decision == "QUALIFIED":
            summary["qualified"] += count
        elif decision == "REJECTED":
            summary["rejected"] += count
        elif decision == "REVIEW_REQUIRED":
            summary["review"] += count
    return summary
