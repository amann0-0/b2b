"""Project service (tenant-scoped CRUD)."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.errors import NotFoundError
from app.models.project import Project


async def get_project(db: AsyncSession, organization_id: uuid.UUID, project_id: uuid.UUID) -> Project:
    project = await db.get(Project, project_id)
    if not project or project.organization_id != organization_id:
        raise NotFoundError("Project not found.")
    return project


async def list_projects(db: AsyncSession, organization_id: uuid.UUID) -> list[Project]:
    result = await db.execute(
        select(Project).where(Project.organization_id == organization_id).order_by(Project.created_at.desc())
    )
    return list(result.scalars().all())


async def create_project(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    data: dict[str, Any],
) -> Project:
    project = Project(
        organization_id=organization_id,
        name=data["name"],
        description=data.get("description"),
        client_name=data.get("client_name"),
        project_type=data.get("project_type", "general"),
        input_schema=data.get("input_schema", {}),
        output_schema=data.get("output_schema", {}),
        processing_rules=data.get("processing_rules", {}),
        exclusion_rules=data.get("exclusion_rules", {}),
        validation_rules=data.get("validation_rules", {}),
        enrichment_settings=data.get("enrichment_settings", {}),
        ai_settings=data.get("ai_settings", {"enabled": True}),
        status=data.get("status", "DRAFT"),
        created_by=user_id,
    )
    db.add(project)
    await record_audit(
        db,
        action="project.create",
        resource_type="project",
        organization_id=organization_id,
        user_id=user_id,
        resource_id=None,
        details={"name": project.name},
    )
    await db.flush()
    return project


async def update_project(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    data: dict[str, Any],
) -> Project:
    project = await get_project(db, organization_id, project_id)
    for field in (
        "name",
        "description",
        "client_name",
        "project_type",
        "input_schema",
        "output_schema",
        "processing_rules",
        "exclusion_rules",
        "validation_rules",
        "enrichment_settings",
        "ai_settings",
        "status",
    ):
        if field in data:
            setattr(project, field, data[field])
    await record_audit(
        db,
        action="project.update",
        resource_type="project",
        organization_id=organization_id,
        user_id=user_id,
        resource_id=str(project.id),
    )
    await db.flush()
    return project


async def delete_project(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    project = await get_project(db, organization_id, project_id)
    await record_audit(
        db,
        action="project.delete",
        resource_type="project",
        organization_id=organization_id,
        user_id=user_id,
        resource_id=str(project.id),
    )
    await db.delete(project)
    await db.flush()
