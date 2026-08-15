"""Rule routes (visual-builder compatible CRUD + versions)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.database import get_session
from app.schemas import RuleCreate, RuleOut, RuleUpdate
from app.services import project_service, rule_service

router = APIRouter(prefix="/rules", tags=["rules"])


def _to_out(r) -> RuleOut:
    return RuleOut(
        id=str(r.id),
        project_id=str(r.project_id),
        name=r.name,
        description=r.description,
        rule_json=r.rule_json,
        version=r.version,
        is_active=r.is_active,
        created_at=r.created_at.isoformat() if r.created_at else "",
    )


@router.get("", response_model=list[RuleOut])
async def list_rules(
    project_id: str,
    ctx=Depends(require_permission("rule:view")),
    db: AsyncSession = Depends(get_session),
):
    await project_service.get_project(db, ctx.organization.id, project_id)
    rules = await rule_service.list_rules(db, ctx.organization.id, project_id)
    return [_to_out(r) for r in rules]


@router.post("", response_model=RuleOut, status_code=201)
async def create_rule(
    project_id: str,
    body: RuleCreate,
    ctx=Depends(require_permission("rule:create")),
    db: AsyncSession = Depends(get_session),
):
    await project_service.get_project(db, ctx.organization.id, project_id)
    rule = await rule_service.create_rule(
        db,
        organization_id=ctx.organization.id,
        project_id=project_id,
        user_id=ctx.user.id,
        name=body.name,
        description=body.description,
        rule_json=body.rule_json,
    )
    await db.commit()
    return _to_out(rule)


@router.get("/{rule_id}", response_model=RuleOut)
async def get_rule(
    rule_id: str,
    ctx=Depends(require_permission("rule:view")),
    db: AsyncSession = Depends(get_session),
):
    rule = await rule_service.get_rule(db, ctx.organization.id, rule_id)
    return _to_out(rule)


@router.patch("/{rule_id}", response_model=RuleOut)
async def update_rule(
    rule_id: str,
    body: RuleUpdate,
    ctx=Depends(require_permission("rule:manage")),
    db: AsyncSession = Depends(get_session),
):
    rule = await rule_service.update_rule(
        db,
        organization_id=ctx.organization.id,
        rule_id=rule_id,
        user_id=ctx.user.id,
        name=body.name,
        description=body.description,
        rule_json=body.rule_json,
        is_active=body.is_active,
    )
    await db.commit()
    return _to_out(rule)


@router.delete("/{rule_id}", status_code=204)
async def delete_rule(
    rule_id: str,
    ctx=Depends(require_permission("rule:manage")),
    db: AsyncSession = Depends(get_session),
):
    await rule_service.delete_rule(db, organization_id=ctx.organization.id, rule_id=rule_id)
    await db.commit()


@router.get("/{rule_id}/versions")
async def rule_versions(
    rule_id: str,
    ctx=Depends(require_permission("rule:view")),
    db: AsyncSession = Depends(get_session),
):
    versions = await rule_service.get_rule_versions(
        db, organization_id=ctx.organization.id, rule_id=rule_id
    )
    return [
        {"version": v.version, "rule_json": v.rule_json, "created_at": v.created_at.isoformat()}
        for v in versions
    ]
