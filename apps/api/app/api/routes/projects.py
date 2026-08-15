"""Project routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.database import get_session
from app.schemas import ProjectCreate, ProjectOut, ProjectUpdate
from app.services import project_service

router = APIRouter(prefix="/projects", tags=["projects"])


def _to_out(p) -> ProjectOut:
    return ProjectOut(
        id=str(p.id),
        organization_id=str(p.organization_id),
        name=p.name,
        description=p.description,
        client_name=p.client_name,
        project_type=p.project_type,
        status=p.status,
        input_schema=p.input_schema,
        output_schema=p.output_schema,
        processing_rules=p.processing_rules,
        exclusion_rules=p.exclusion_rules,
        validation_rules=p.validation_rules,
        enrichment_settings=p.enrichment_settings,
        ai_settings=p.ai_settings,
        created_at=p.created_at.isoformat() if p.created_at else "",
        updated_at=p.updated_at.isoformat() if p.updated_at else "",
    )


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    ctx=Depends(require_permission("project:view")),
    db: AsyncSession = Depends(get_session),
):
    projects = await project_service.list_projects(db, ctx.organization.id)
    return [_to_out(p) for p in projects]


@router.post("", response_model=ProjectOut, status_code=201)
async def create_project(
    body: ProjectCreate,
    ctx=Depends(require_permission("project:create")),
    db: AsyncSession = Depends(get_session),
):
    project = await project_service.create_project(
        db,
        organization_id=ctx.organization.id,
        user_id=ctx.user.id,
        data=body.model_dump(),
    )
    await db.commit()
    return _to_out(project)


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(
    project_id: str,
    ctx=Depends(require_permission("project:view")),
    db: AsyncSession = Depends(get_session),
):
    project = await project_service.get_project(db, ctx.organization.id, project_id)
    return _to_out(project)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: str,
    body: ProjectUpdate,
    ctx=Depends(require_permission("project:manage")),
    db: AsyncSession = Depends(get_session),
):
    project = await project_service.update_project(
        db,
        organization_id=ctx.organization.id,
        project_id=project_id,
        user_id=ctx.user.id,
        data=body.model_dump(exclude_none=True),
    )
    await db.commit()
    return _to_out(project)


@router.delete("/{project_id}", status_code=204)
async def delete_project(
    project_id: str,
    ctx=Depends(require_permission("project:manage")),
    db: AsyncSession = Depends(get_session),
):
    await project_service.delete_project(
        db,
        organization_id=ctx.organization.id,
        project_id=project_id,
        user_id=ctx.user.id,
    )
    await db.commit()
