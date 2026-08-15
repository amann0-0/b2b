"""Organization and membership services."""
from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.rbac import can_manage_member, get_role
from app.models.enums import Role
from app.models.organization import Organization, Subscription
from app.models.user import OrganizationMember, User


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "org"


async def create_organization(
    db: AsyncSession,
    *,
    name: str,
    owner: User,
    plan: str = "FREE",
) -> Organization:
    org = Organization(name=name, slug=_slugify(name) + "-" + uuid.uuid4().hex[:6], plan=plan)
    db.add(org)
    await db.flush()
    member = OrganizationMember(organization_id=org.id, user_id=owner.id, role=Role.ORG_ADMIN.value)
    db.add(member)
    sub = Subscription(organization_id=org.id, plan=plan, status="ACTIVE")
    db.add(sub)
    await record_audit(
        db,
        action="organization.create",
        resource_type="organization",
        organization_id=org.id,
        user_id=owner.id,
        resource_id=str(org.id),
        details={"name": name},
    )
    await db.flush()
    return org


async def list_members(db: AsyncSession, organization_id: uuid.UUID) -> list:
    result = await db.execute(
        select(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .where(OrganizationMember.organization_id == organization_id)
        .order_by(OrganizationMember.created_at)
    )
    return [
        {
            "id": str(m.id),
            "user_id": str(u.id),
            "email": u.email,
            "full_name": u.full_name,
            "role": m.role,
            "created_at": m.created_at.isoformat(),
        }
        for m, u in result.all()
    ]


async def add_member(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str,
    actor_role: Role,
    actor: User,
    ip: str,
    ua: str,
) -> OrganizationMember:
    target_role = get_role(role)
    if not can_manage_member(actor_role, target_role):
        raise ForbiddenError("You cannot assign this role.")

    existing = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError("User is already a member.")

    member = OrganizationMember(organization_id=organization_id, user_id=user_id, role=role)
    db.add(member)
    await record_audit(
        db,
        action="organization.member_added",
        resource_type="organization_member",
        organization_id=organization_id,
        user_id=actor.id,
        resource_id=str(user_id),
        details={"role": role},
        ip_address=ip,
        user_agent=ua,
    )
    await db.flush()
    return member


async def update_member_role(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    member_id: uuid.UUID,
    role: str,
    actor_role: Role,
    actor: User,
) -> OrganizationMember:
    member = await db.get(OrganizationMember, member_id)
    if not member or member.organization_id != organization_id:
        raise NotFoundError("Membership not found.")
    target_role = get_role(role)
    if not can_manage_member(actor_role, target_role):
        raise ForbiddenError("You cannot assign this role.")
    member.role = role
    await record_audit(
        db,
        action="organization.member_role_updated",
        resource_type="organization_member",
        organization_id=organization_id,
        user_id=actor.id,
        resource_id=str(member_id),
        details={"role": role},
    )
    await db.flush()
    return member


async def remove_member(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    member_id: uuid.UUID,
    actor_role: Role,
    actor: User,
) -> None:
    member = await db.get(OrganizationMember, member_id)
    if not member or member.organization_id != organization_id:
        raise NotFoundError("Membership not found.")
    if not can_manage_member(actor_role, get_role(member.role)):
        raise ForbiddenError("You cannot remove this member.")
    if member.user_id == actor.id:
        raise ForbiddenError("You cannot remove yourself.")
    await record_audit(
        db,
        action="organization.member_removed",
        resource_type="organization_member",
        organization_id=organization_id,
        user_id=actor.id,
        resource_id=str(member_id),
    )
    await db.delete(member)
    await db.flush()
