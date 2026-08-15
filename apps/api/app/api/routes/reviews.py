"""Review queue routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.database import get_session
from app.schemas import ReviewAction, ReviewOut
from app.services import review_service

router = APIRouter(prefix="/reviews", tags=["reviews"])


def _to_out(r, record=None) -> ReviewOut:
    return ReviewOut(
        id=str(r.id),
        record_id=str(r.record_id),
        status=r.status,
        original_decision=r.original_decision,
        final_decision=r.final_decision,
        review_note=r.review_note,
        created_at=r.created_at.isoformat() if r.created_at else None,
        record=record or {},
    )


@router.get("")
async def list_reviews(
    project_id: str,
    dataset_id: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    ctx=Depends(require_permission("review:view")),
    db: AsyncSession = Depends(get_session),
):
    result = await review_service.list_reviews(
        db,
        organization_id=ctx.organization.id,
        project_id=project_id,
        dataset_id=dataset_id,
        status=status,
        page=page,
        page_size=page_size,
    )
    return result


@router.get("/{review_id}", response_model=ReviewOut)
async def get_review(
    review_id: str,
    ctx=Depends(require_permission("review:view")),
    db: AsyncSession = Depends(get_session),
):
    review = await review_service.get_review(db, ctx.organization.id, review_id)
    return _to_out(review)


@router.post("/{review_id}/decide", response_model=ReviewOut)
async def decide_review(
    review_id: str,
    body: ReviewAction,
    request: Request,
    ctx=Depends(require_permission("review:manage")),
    db: AsyncSession = Depends(get_session),
):
    ip = request.client.host if request.client else ""
    ua = request.headers.get("user-agent", "")
    review = await review_service.decide_review(
        db,
        review_id=review_id,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        action=body.action,
        note=body.note,
        edited_data=body.edited_data,
        ip=ip,
        ua=ua,
    )
    await db.commit()
    return _to_out(review)
