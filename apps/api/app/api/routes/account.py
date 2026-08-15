"""Usage, API keys, webhooks, and audit log routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.database import get_session
from app.schemas import (
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyOut,
    PlanOut,
    UsageOut,
    WebhookCreate,
    WebhookOut,
    WebhookUpdate,
)
from app.services import api_key_service, usage_service, webhook_service

router = APIRouter(tags=["account"])


# ---------- Usage ----------
@router.get("/usage", response_model=UsageOut)
async def usage(
    project_id: str | None = None,
    days: int = Query(30, ge=1, le=365),
    ctx=Depends(require_permission("usage:view")),
    db: AsyncSession = Depends(get_session),
):
    return await usage_service.usage_summary(
        db, organization_id=ctx.organization.id, project_id=project_id, days=days
    )


@router.get("/usage/plan", response_model=PlanOut)
async def plan(
    ctx=Depends(require_permission("usage:view")),
    db: AsyncSession = Depends(get_session),
):
    return await usage_service.organization_plan(db, ctx.organization.id)


# ---------- API keys ----------
@router.get("/api-keys", response_model=list[ApiKeyOut])
async def list_api_keys(
    ctx=Depends(require_permission("api_key:manage")),
    db: AsyncSession = Depends(get_session),
):
    keys = await api_key_service.list_api_keys(db, ctx.organization.id)
    return [
        ApiKeyOut(
            id=str(k.id),
            name=k.name,
            key_prefix=k.key_prefix,
            scopes=k.scopes,
            is_active=k.is_active,
            created_at=k.created_at.isoformat() if k.created_at else "",
            last_used_at=k.last_used_at.isoformat() if k.last_used_at else None,
        )
        for k in keys
    ]


@router.post("/api-keys", response_model=ApiKeyCreated, status_code=201)
async def create_api_key(
    body: ApiKeyCreate,
    ctx=Depends(require_permission("api_key:manage")),
    db: AsyncSession = Depends(get_session),
):
    key, full_key = await api_key_service.create_api_key(
        db,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        name=body.name,
        scopes=body.scopes,
    )
    await db.commit()
    return ApiKeyCreated(
        id=str(key.id),
        name=key.name,
        key_prefix=key.key_prefix,
        scopes=key.scopes,
        is_active=key.is_active,
        created_at=key.created_at.isoformat() if key.created_at else "",
        last_used_at=None,
        full_key=full_key,
    )


@router.delete("/api-keys/{api_key_id}", status_code=204)
async def revoke_api_key(
    api_key_id: str,
    ctx=Depends(require_permission("api_key:manage")),
    db: AsyncSession = Depends(get_session),
):
    await api_key_service.revoke_api_key(
        db,
        organization_id=ctx.organization.id,
        api_key_id=api_key_id,
        user_id=ctx.user.id,
    )
    await db.commit()


# ---------- Webhooks ----------
@router.get("/webhooks", response_model=list[WebhookOut])
async def list_webhooks(
    ctx=Depends(require_permission("webhook:manage")),
    db: AsyncSession = Depends(get_session),
):
    webhooks = await webhook_service.list_webhooks(db, ctx.organization.id)
    return [
        WebhookOut(
            id=str(w.id),
            name=w.name,
            url=w.url,
            events=w.events,
            is_active=w.is_active,
            created_at=w.created_at.isoformat() if w.created_at else "",
        )
        for w in webhooks
    ]


@router.post("/webhooks", response_model=WebhookOut, status_code=201)
async def create_webhook(
    body: WebhookCreate,
    ctx=Depends(require_permission("webhook:manage")),
    db: AsyncSession = Depends(get_session),
):
    webhook = await webhook_service.create_webhook(
        db,
        organization_id=ctx.organization.id,
        name=body.name,
        url=body.url,
        events=body.events,
        user_id=ctx.user.id,
    )
    await db.commit()
    return WebhookOut(
        id=str(webhook.id),
        name=webhook.name,
        url=webhook.url,
        events=webhook.events,
        is_active=webhook.is_active,
        created_at=webhook.created_at.isoformat() if webhook.created_at else "",
    )


@router.patch("/webhooks/{webhook_id}", response_model=WebhookOut)
async def update_webhook(
    webhook_id: str,
    body: WebhookUpdate,
    ctx=Depends(require_permission("webhook:manage")),
    db: AsyncSession = Depends(get_session),
):
    webhook = await webhook_service.update_webhook(
        db,
        organization_id=ctx.organization.id,
        webhook_id=webhook_id,
        data=body.model_dump(exclude_none=True),
    )
    await db.commit()
    return WebhookOut(
        id=str(webhook.id),
        name=webhook.name,
        url=webhook.url,
        events=webhook.events,
        is_active=webhook.is_active,
        created_at=webhook.created_at.isoformat() if webhook.created_at else "",
    )


@router.delete("/webhooks/{webhook_id}", status_code=204)
async def delete_webhook(
    webhook_id: str,
    ctx=Depends(require_permission("webhook:manage")),
    db: AsyncSession = Depends(get_session),
):
    await webhook_service.delete_webhook(
        db, organization_id=ctx.organization.id, webhook_id=webhook_id
    )
    await db.commit()


# ---------- Audit logs ----------
@router.get("/audit-logs")
async def audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    ctx=Depends(require_permission("audit:view")),
    db: AsyncSession = Depends(get_session),
):
    from sqlalchemy import func

    from app.models.misc import AuditLog

    count = (
        await db.execute(
            select(func.count(AuditLog.id)).where(AuditLog.organization_id == ctx.organization.id)
        )
    ).scalar_one()
    rows = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.organization_id == ctx.organization.id)
            .order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(a.id),
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "details": a.details,
                "ip_address": a.ip_address,
                "created_at": a.created_at.isoformat() if a.created_at else "",
            }
            for a in rows
        ],
        "total": count,
        "page": page,
        "page_size": page_size,
    }
