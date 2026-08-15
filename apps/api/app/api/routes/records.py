"""Record query routes (server-side table)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.core.errors import NotFoundError
from app.database import get_session
from app.schemas import DecisionSummary
from app.services import record_service

router = APIRouter(prefix="/records", tags=["records"])


@router.get("")
async def list_records(
    dataset_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    status: str | None = None,
    decision: str | None = None,
    search: str | None = None,
    sort: str = "row_number",
    duplicate_only: bool = False,
    ctx=Depends(require_permission("record:view")),
    db: AsyncSession = Depends(get_session),
):
    from app.models.dataset import Dataset

    dataset = await db.get(Dataset, dataset_id)
    if not dataset or dataset.organization_id != ctx.organization.id:
        raise NotFoundError("Dataset not found.")
    return await record_service.query_records(
        db,
        organization_id=ctx.organization.id,
        dataset_id=dataset_id,
        project_id=dataset.project_id,
        page=page,
        page_size=page_size,
        status=status,
        decision=decision,
        search=search,
        sort=sort,
        duplicate_only=duplicate_only,
    )


@router.get("/summary", response_model=DecisionSummary)
async def record_summary(
    dataset_id: str,
    ctx=Depends(require_permission("record:view")),
    db: AsyncSession = Depends(get_session),
):
    from app.models.dataset import Dataset

    dataset = await db.get(Dataset, dataset_id)
    if not dataset or dataset.organization_id != ctx.organization.id:
        raise NotFoundError("Dataset not found.")
    return await record_service.decision_summary(
        db, organization_id=ctx.organization.id, dataset_id=dataset_id
    )


@router.get("/{record_id}")
async def record_detail(
    record_id: str,
    dataset_id: str,
    ctx=Depends(require_permission("record:view")),
    db: AsyncSession = Depends(get_session),
):
    return await record_service.get_record_detail(
        db,
        organization_id=ctx.organization.id,
        dataset_id=dataset_id,
        record_id=record_id,
    )
