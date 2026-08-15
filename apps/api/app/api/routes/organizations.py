"""Organization and team routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_org_context, require_permission
from app.database import get_session
from app.schemas import MemberAdd, MemberOut, MemberRoleUpdate, OrganizationCreate, OrganizationOut
from app.services import organization_service

router = APIRouter(tags=["organizations"])


@router.get("/organizations")
async def list_orgs(ctx=Depends(get_org_context)):
    org = ctx.organization
    return OrganizationOut(id=str(org.id), name=org.name, slug=org.slug, plan=org.plan, role=ctx.role.value)


@router.post("/organizations", status_code=201)
async def create_org(
    body: OrganizationCreate,
    ctx=Depends(require_permission("org:manage")),
    db: AsyncSession = Depends(get_session),
):
    org = await organization_service.create_organization(
        db, name=body.name, owner=ctx.user
    )
    await db.commit()
    return OrganizationOut(id=str(org.id), name=org.name, slug=org.slug, plan=org.plan, role=ctx.role.value)


@router.get("/organizations/members", response_model=list[MemberOut])
async def list_members(
    ctx=Depends(require_permission("member:view")),
    db: AsyncSession = Depends(get_session),
):
    members = await organization_service.list_members(db, ctx.organization.id)
    return members


@router.post("/organizations/members", status_code=201)
async def add_member(
    body: MemberAdd,
    request: Request,
    ctx=Depends(require_permission("member:manage")),
    db: AsyncSession = Depends(get_session),
):
    ip = request.client.host if request.client else ""
    ua = request.headers.get("user-agent", "")
    member = await organization_service.add_member(
        db,
        organization_id=ctx.organization.id,
        user_id=body.user_id,
        role=body.role,
        actor_role=ctx.role,
        actor=ctx.user,
        ip=ip,
        ua=ua,
    )
    await db.commit()
    return {"id": str(member.id), "user_id": str(member.user_id), "role": member.role}


@router.patch("/organizations/members/{member_id}")
async def update_member_role(
    member_id: str,
    body: MemberRoleUpdate,
    ctx=Depends(require_permission("member:manage")),
    db: AsyncSession = Depends(get_session),
):
    member = await organization_service.update_member_role(
        db,
        organization_id=ctx.organization.id,
        member_id=member_id,
        role=body.role,
        actor_role=ctx.role,
        actor=ctx.user,
    )
    await db.commit()
    return {"id": str(member.id), "role": member.role}


@router.delete("/organizations/members/{member_id}", status_code=204)
async def remove_member(
    member_id: str,
    ctx=Depends(require_permission("member:manage")),
    db: AsyncSession = Depends(get_session),
):
    await organization_service.remove_member(
        db,
        organization_id=ctx.organization.id,
        member_id=member_id,
        actor_role=ctx.role,
        actor=ctx.user,
    )
    await db.commit()
