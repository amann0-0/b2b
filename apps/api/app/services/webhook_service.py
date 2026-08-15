"""Webhook service — signed deliveries with retry."""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import uuid
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.errors import NotFoundError, ValidationFailedError
from app.models.misc import Webhook, WebhookDelivery

log = logging.getLogger(__name__)


def sign_payload(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


async def create_webhook(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    name: str,
    url: str,
    events: list[str],
    user_id: uuid.UUID,
) -> Webhook:
    if not url.startswith(("https://", "http://")):
        raise ValidationFailedError("Webhook URL must be http(s).")
    if not events:
        raise ValidationFailedError("Select at least one event.")
    secret = settings.webhook_signing_secret or uuid.uuid4().hex
    webhook = Webhook(
        organization_id=organization_id,
        name=name,
        url=url,
        events=events,
        secret=secret,
    )
    db.add(webhook)
    await db.flush()
    return webhook


async def list_webhooks(db: AsyncSession, organization_id: uuid.UUID) -> list[Webhook]:
    result = await db.execute(
        select(Webhook).where(Webhook.organization_id == organization_id).order_by(Webhook.created_at.desc())
    )
    return list(result.scalars().all())


async def get_webhook(db: AsyncSession, organization_id: uuid.UUID, webhook_id: uuid.UUID) -> Webhook:
    webhook = await db.get(Webhook, webhook_id)
    if not webhook or webhook.organization_id != organization_id:
        raise NotFoundError("Webhook not found.")
    return webhook


async def update_webhook(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    webhook_id: uuid.UUID,
    data: dict[str, Any],
) -> Webhook:
    webhook = await get_webhook(db, organization_id, webhook_id)
    for field in ("name", "url", "events", "is_active"):
        if field in data:
            setattr(webhook, field, data[field])
    await db.flush()
    return webhook


async def delete_webhook(
    db: AsyncSession, *, organization_id: uuid.UUID, webhook_id: uuid.UUID
) -> None:
    webhook = await get_webhook(db, organization_id, webhook_id)
    await db.delete(webhook)
    await db.flush()


async def dispatch_event(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    event: str,
    payload: dict[str, Any],
) -> None:
    """Deliver an event to matching webhooks with HMAC signature and retry."""
    webhooks = (
        await db.execute(
            select(Webhook).where(
                Webhook.organization_id == organization_id,
                Webhook.is_active.is_(True),
            )
        )
    ).scalars().all()
    for webhook in webhooks:
        if event not in webhook.events:
            continue
        delivery = WebhookDelivery(
            webhook_id=webhook.id,
            event=event,
            payload=payload,
            status="PENDING",
        )
        db.add(delivery)
        await db.flush()
        _deliver_later(webhook, delivery)


def _deliver_later(webhook: Webhook, delivery: WebhookDelivery) -> None:
    """Fire-and-forget delivery (blocking client call is avoided)."""
    with contextlib.suppress(RuntimeError):
        asyncio.get_running_loop().create_task(_deliver(webhook, delivery))


async def _deliver(webhook: Webhook, delivery: WebhookDelivery, max_attempts: int = 3) -> None:
    body = json.dumps({"event": delivery.event, "payload": delivery.payload}).encode("utf-8")
    signature = sign_payload(webhook.secret, body)
    headers = {
        "Content-Type": "application/json",
        "X-DataQualify-Signature": f"sha256={signature}",
        "X-DataQualify-Event": delivery.event,
        "User-Agent": "DataQualify-Webhook/0.1",
    }
    for attempt in range(1, max_attempts + 1):
        delivery.attempts = attempt
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(webhook.url, content=body, headers=headers)
            if resp.status_code < 400:
                delivery.status = "DELIVERED"
                delivery.last_error = None
                break
            delivery.last_error = f"HTTP {resp.status_code}"
        except httpx.HTTPError as exc:
            delivery.last_error = f"{exc.__class__.__name__}: {exc}"
        if attempt < max_attempts:
            await asyncio.sleep(min(2 ** (attempt - 1), 8))
    if delivery.status != "DELIVERED":
        delivery.status = "FAILED"
