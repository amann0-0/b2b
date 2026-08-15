"""Usage and billing-readiness helpers."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.misc import UsageEvent

PLAN_LIMITS: dict[str, dict[str, Any]] = {
    "FREE": {"records_per_month": 1000, "ai_credits_per_month": 100, "max_upload_mb": 50},
    "STARTER": {"records_per_month": 50000, "ai_credits_per_month": 5000, "max_upload_mb": 200},
    "BUSINESS": {"records_per_month": 500000, "ai_credits_per_month": 50000, "max_upload_mb": 2000},
    "ENTERPRISE": {"records_per_month": 5000000, "ai_credits_per_month": 500000, "max_upload_mb": 20000},
}


async def track_usage(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID | None,
    event_type: str,
    quantity: float = 1,
    unit: str = "records",
    metadata: dict[str, Any] | None = None,
) -> UsageEvent:
    event = UsageEvent(
        organization_id=organization_id,
        project_id=project_id,
        event_type=event_type,
        quantity=quantity,
        unit=unit,
        meta_data=metadata or {},
    )
    db.add(event)
    await db.flush()
    return event


async def usage_summary(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID | None = None,
    days: int = 30,
) -> dict[str, Any]:
    query = select(
        UsageEvent.event_type,
        func.sum(UsageEvent.quantity),
    ).where(UsageEvent.organization_id == organization_id)
    if project_id:
        query = query.where(UsageEvent.project_id == project_id)
    query = query.group_by(UsageEvent.event_type)
    rows = (await db.execute(query)).all()

    summary: dict[str, Any] = {"records_processed": 0, "ai_cost_usd": 0.0, "exports": 0, "by_type": {}}
    for event_type, total in rows:
        summary["by_type"][event_type] = float(total)
        if event_type == "records.processed":
            summary["records_processed"] += int(total)
        elif event_type == "ai.estimated_cost":
            summary["ai_cost_usd"] += float(total)
        elif event_type == "export.created":
            summary["exports"] += int(total)
    return summary


async def organization_plan(db: AsyncSession, organization_id: uuid.UUID) -> dict[str, Any]:
    from app.models.organization import Organization, Subscription

    org = await db.get(Organization, organization_id)
    plan_name = org.plan if org else "FREE"
    sub = (
        await db.execute(select(Subscription).where(Subscription.organization_id == organization_id))
    ).scalar_one_or_none()
    return {
        "plan": plan_name,
        "limits": PLAN_LIMITS.get(plan_name, PLAN_LIMITS["FREE"]),
        "status": sub.status if sub else "ACTIVE",
        "provider": sub.provider if sub else "local",
    }
