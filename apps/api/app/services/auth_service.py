"""Authentication service: register, login, sessions, password reset."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.errors import ConflictError, UnauthorizedError, ValidationFailedError
from app.core.security import (
    create_access_token,
    generate_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.enums import Role
from app.models.organization import Organization
from app.models.user import OrganizationMember, Session, User

SESSION_TTL_HOURS = 30 * 24  # 30 days


def _new_session(user_id: uuid.UUID, token: str, ip: str, ua: str) -> Session:
    return Session(
        user_id=user_id,
        token_hash=hash_token(token),
        expires_at=datetime.now(UTC) + timedelta(hours=SESSION_TTL_HOURS),
        ip_address=ip,
        user_agent=ua[:512] if ua else None,
    )


async def register_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    full_name: str,
    ip: str,
    ua: str,
    org_name: str | None = None,
) -> tuple[User, str, Organization, OrganizationMember]:
    email_norm = email.strip().lower()
    if len(password) < 8:
        raise ValidationFailedError("Password must be at least 8 characters.")

    existing = (
        await db.execute(select(User).where(User.email == email_norm))
    ).scalar_one_or_none()
    if existing:
        raise ConflictError("An account with this email already exists.")

    user = User(
        email=email_norm,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        email_verification_token=generate_token(),
    )
    db.add(user)
    await db.flush()

    org = Organization(
        name=(org_name or f"{full_name.strip()}'s Organization").strip(),
        slug=_slugify(org_name or full_name or "org") + "-" + uuid.uuid4().hex[:6],
    )
    db.add(org)
    await db.flush()

    member = OrganizationMember(organization_id=org.id, user_id=user.id, role=Role.ORG_ADMIN)
    db.add(member)
    await db.flush()

    token = create_access_token(str(user.id), {"sid": None})
    await record_audit(
        db,
        action="auth.register",
        resource_type="user",
        user_id=user.id,
        organization_id=org.id,
        resource_id=str(user.id),
        ip_address=ip,
        user_agent=ua,
    )
    return user, token, org, member


async def create_session(db: AsyncSession, user_id: uuid.UUID, ip: str, ua: str) -> tuple[str, Session]:
    token = generate_token()
    session = _new_session(user_id, token, ip, ua)
    db.add(session)
    await db.flush()
    access_token = create_access_token(str(user_id), {"sid": str(session.id)})
    return access_token, session


async def login(
    db: AsyncSession, *, email: str, password: str, ip: str, ua: str
) -> tuple[User, str]:
    email_norm = email.strip().lower()
    user = (await db.execute(select(User).where(User.email == email_norm))).scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        await record_audit(
            db,
            action="auth.login_failed",
            resource_type="user",
            user_id=user.id if user else None,
            ip_address=ip,
            user_agent=ua,
            details={"email": email_norm},
        )
        raise UnauthorizedError("Invalid email or password.")

    if not user.is_active:
        raise UnauthorizedError("Account is disabled.")

    access_token, _ = await create_session(db, user.id, ip, ua)
    await record_audit(
        db,
        action="auth.login",
        resource_type="user",
        user_id=user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return user, access_token


async def logout(db: AsyncSession, session_id: str | None, ip: str, ua: str) -> None:
    if session_id:
        session = await db.get(Session, session_id)
        if session and session.revoked_at is None:
            session.revoked_at = datetime.now(UTC)
            await record_audit(
                db,
                action="auth.logout",
                resource_type="session",
                user_id=session.user_id,
                resource_id=str(session.id),
                ip_address=ip,
                user_agent=ua,
            )


async def revoke_all_sessions(db: AsyncSession, user_id: uuid.UUID) -> int:
    result = await db.execute(
        select(Session).where(Session.user_id == user_id, Session.revoked_at.is_(None))
    )
    sessions = result.scalars().all()
    now = datetime.now(UTC)
    for s in sessions:
        s.revoked_at = now
    return len(sessions)


def _slugify(value: str) -> str:
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "org"
