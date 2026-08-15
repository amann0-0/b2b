"""FastAPI dependencies: auth, tenant context, RBAC checks."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.rbac import has_permission
from app.core.security import decode_access_token
from app.database import get_session
from app.models.enums import Role
from app.models.organization import Organization
from app.models.user import OrganizationMember, Session, User

ACCESS_COOKIE = "dq_access"


@dataclass
class OrgContext:
    user: User
    organization: Organization
    role: Role
    session: Session | None = None


def _extract_token(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(ACCESS_COOKIE)


async def get_current_user(
    request: Request, db: AsyncSession = Depends(get_session)
) -> User:
    token = _extract_token(request)
    if not token:
        raise UnauthorizedError("Authentication required.")
    payload = decode_access_token(token)
    if not payload:
        raise UnauthorizedError("Invalid or expired token.")
    user_id = payload.get("sub")
    session_id = payload.get("sid")
    if not user_id:
        raise UnauthorizedError("Invalid token payload.")

    user = await db.get(User, user_id)
    if not user or not user.is_active:
        raise UnauthorizedError("Account is inactive or does not exist.")

    if session_id:
        session = await db.get(Session, session_id)
        if not session or session.revoked_at is not None:
            raise UnauthorizedError("Session has been revoked.")
        if session.user_id != user.id:
            raise UnauthorizedError("Session does not match user.")

    request.state.user = user
    return user


async def get_org_context(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> OrgContext:
    header_org = request.headers.get("X-Organization-Id")
    membership = None

    if header_org:
        membership = (
            await db.execute(
                select(OrganizationMember).where(
                    OrganizationMember.organization_id == header_org,
                    OrganizationMember.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if not membership:
            raise ForbiddenError("You do not belong to this organization.")
    else:
        membership = (
            await db.execute(
                select(OrganizationMember)
                .where(OrganizationMember.user_id == user.id)
                .order_by(OrganizationMember.created_at)
                .limit(1)
            )
        ).scalar_one_or_none()
        if not membership:
            raise ForbiddenError("You are not a member of any organization.")

    org = await db.get(Organization, membership.organization_id)
    if not org:
        raise ForbiddenError("Organization not found.")
    if org.status != "active" and not user.is_platform_owner:
        raise ForbiddenError("Organization is not active.")

    request.state.org = org
    request.state.role = membership.role
    return OrgContext(user=user, organization=org, role=get_role(membership.role))


def get_role(value: str) -> Role:
    try:
        return Role(value)
    except ValueError:
        return Role.VIEWER


def require_permission(permission: str):
    async def _checker(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if not has_permission(ctx.role, permission):
            raise ForbiddenError(f"Missing permission: {permission}")
        return ctx

    return _checker
