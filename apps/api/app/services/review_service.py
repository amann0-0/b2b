"""Human review queue service."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.errors import NotFoundError, ValidationFailedError
from app.models.dataset import Record, RecordDecision
from app.models.enums import Decision, ReviewStatus
from app.models.job import Review


async def get_review(db: AsyncSession, organization_id: uuid.UUID, review_id: uuid.UUID) -> Review:
    review = await db.get(Review, review_id)
    if not review or review.organization_id != organization_id:
        raise NotFoundError("Review item not found.")
    return review


async def list_reviews(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    base = select(Review).where(
        Review.organization_id == organization_id,
        Review.project_id == project_id,
    )
    count_q = select(func.count(Review.id)).where(
        Review.organization_id == organization_id,
        Review.project_id == project_id,
    )
    if dataset_id:
        base = base.where(Review.dataset_id == dataset_id)
        count_q = count_q.where(Review.dataset_id == dataset_id)
    if status:
        base = base.where(Review.status == status)
        count_q = count_q.where(Review.status == status)

    total = (await db.execute(count_q)).scalar_one()
    rows = (
        await db.execute(
            base.order_by(Review.created_at.asc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()

    items = []
    for r in rows:
        record = await db.get(Record, r.record_id)
        items.append(
            {
                "id": str(r.id),
                "record_id": str(r.record_id),
                "status": r.status,
                "original_decision": r.original_decision,
                "final_decision": r.final_decision,
                "review_note": r.review_note,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "record": {
                    "row_number": record.row_number if record else None,
                    "original_data": record.original_data if record else {},
                    "normalized_data": record.normalized_data if record else {},
                },
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


async def create_review_items_for_dataset(
    db: AsyncSession, *, dataset_id: uuid.UUID, project_id: uuid.UUID, organization_id: uuid.UUID
) -> int:
    """Create Review rows for every REVIEW_REQUIRED decision (called after processing)."""
    decisions = (
        await db.execute(
            select(RecordDecision).where(
                RecordDecision.dataset_id == dataset_id,
                RecordDecision.decision == Decision.REVIEW_REQUIRED.value,
            )
        )
    ).scalars().all()
    existing = set(
        (
            await db.execute(
                select(Review.record_id).where(
                    Review.dataset_id == dataset_id,
                    Review.organization_id == organization_id,
                )
            )
        ).scalars().all()
    )
    created = 0
    for d in decisions:
        if d.record_id in existing:
            continue
        db.add(
            Review(
                organization_id=organization_id,
                project_id=project_id,
                dataset_id=dataset_id,
                record_id=d.record_id,
                status=ReviewStatus.PENDING.value,
                original_decision=d.decision,
            )
        )
        created += 1
    await db.flush()
    return created


async def decide_review(
    db: AsyncSession,
    *,
    review_id: uuid.UUID,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    action: str,
    note: str | None = None,
    edited_data: dict[str, Any] | None = None,
    ip: str = "",
    ua: str = "",
) -> Review:
    review = await get_review(db, organization_id, review_id)
    if review.status != ReviewStatus.PENDING.value:
        raise ValidationFailedError("This review item is already resolved.")

    action_map = {
        "approve": (ReviewStatus.APPROVED.value, Decision.QUALIFIED.value),
        "reject": (ReviewStatus.REJECTED.value, Decision.REJECTED.value),
        "escalate": (ReviewStatus.ESCALATED.value, None),
        "edit": (ReviewStatus.EDITED.value, Decision.QUALIFIED.value),
    }
    if action not in action_map:
        raise ValidationFailedError(f"Unknown review action: {action}")

    review.status, final_decision = action_map[action]
    review.final_decision = final_decision
    review.review_note = note
    review.reviewed_by = user_id
    review.reviewed_at = datetime.now(UTC)

    decision = (
        await db.execute(
            select(RecordDecision).where(RecordDecision.record_id == review.record_id)
        )
    ).scalar_one_or_none()
    if decision:
        if final_decision:
            decision.decision = final_decision
        decision.reviewed_by = user_id
        decision.reviewed_at = datetime.now(UTC).isoformat()
        decision.review_action = action
        if action == "edit" and edited_data is not None:
            record = await db.get(Record, review.record_id)
            if record:
                record.original_data = edited_data

    await record_audit(
        db,
        action=f"review.{action}",
        resource_type="review",
        organization_id=organization_id,
        user_id=user_id,
        resource_id=str(review.id),
        details={"final_decision": final_decision, "note": note},
        ip_address=ip,
        user_agent=ua,
    )
    await db.flush()
    return review
