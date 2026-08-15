"""API key service — scoped keys for programmatic access."""
from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.errors import NotFoundError
from app.core.security import hash_token
from app.models.organization import ApiKey


def generate_api_key() -> tuple[str, str, str]:
    """Return (full_key, prefix, key_hash). Full key shown once."""
    raw = secrets.token_urlsafe(32)
    prefix = raw[:10]
    return f"dq_{raw}", prefix, hash_token(raw)


async def create_api_key(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str,
    scopes: list[str],
) -> tuple[ApiKey, str]:
    full_key, prefix, key_hash = generate_api_key()
    key = ApiKey(
        organization_id=organization_id,
        name=name,
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=scopes,
    )
    db.add(key)
    await record_audit(
        db,
        action="api_key.create",
        resource_type="api_key",
        organization_id=organization_id,
        user_id=user_id,
        resource_id=str(key.id),
        details={"name": name, "scopes": scopes},
    )
    await db.flush()
    return key, full_key


async def list_api_keys(db: AsyncSession, organization_id: uuid.UUID) -> list[ApiKey]:
    result = await db.execute(
        select(ApiKey).where(ApiKey.organization_id == organization_id).order_by(ApiKey.created_at.desc())
    )
    return list(result.scalars().all())


async def revoke_api_key(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    api_key_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    key = await db.get(ApiKey, api_key_id)
    if not key or key.organization_id != organization_id:
        raise NotFoundError("API key not found.")
    key.is_active = False
    await record_audit(
        db,
        action="api_key.revoke",
        resource_type="api_key",
        organization_id=organization_id,
        user_id=user_id,
        resource_id=str(key.id),
    )
    await db.flush()


async def authenticate_api_key(
    db: AsyncSession, token: str
) -> ApiKey | None:
    from app.core.security import hash_token

    key_hash = hash_token(token)
    key = (
        await db.execute(
            select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active.is_(True))
        )
    ).scalar_one_or_none()
    if key and (key.expires_at is None or key.expires_at > datetime.now(UTC)):
        key.last_used_at = datetime.now(UTC)
        await db.flush()
        return key
    return None
