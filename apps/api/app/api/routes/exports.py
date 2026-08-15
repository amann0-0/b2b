"""Export routes — async generation + download."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.core.errors import NotFoundError
from app.database import get_session
from app.models.dataset import Dataset
from app.schemas import ExportCreate, ExportOut
from app.services import export_service
from app.storage.s3 import get_storage

router = APIRouter(prefix="/exports", tags=["exports"])


def _to_out(e, download_url=None) -> ExportOut:
    return ExportOut(
        id=str(e.id),
        project_id=str(e.project_id),
        dataset_id=str(e.dataset_id) if e.dataset_id else None,
        file_format=e.file_format,
        status=e.status,
        row_count=e.row_count,
        filters=e.filters,
        completed_at=e.completed_at.isoformat() if e.completed_at else None,
        error_message=e.error_message,
        download_url=download_url,
        created_at=e.created_at.isoformat() if e.created_at else None,
    )


@router.get("")
async def list_exports(
    project_id: str,
    ctx=Depends(require_permission("export:view")),
    db: AsyncSession = Depends(get_session),
):
    exports = await export_service.list_exports(db, ctx.organization.id, project_id)
    return [_to_out(e) for e in exports]


@router.post("", response_model=ExportOut, status_code=201)
async def create_export(
    body: ExportCreate,
    ctx=Depends(require_permission("export:create")),
    db: AsyncSession = Depends(get_session),
):
    dataset = await db.get(Dataset, body.dataset_id)
    if not dataset or dataset.organization_id != ctx.organization.id:
        raise NotFoundError("Dataset not found.")
    export = await export_service.create_export(
        db,
        organization_id=ctx.organization.id,
        project_id=dataset.project_id,
        dataset_id=dataset.id,
        user_id=ctx.user.id,
        file_format=body.file_format,
        filters=body.filters,
    )
    await db.commit()

    async def _run() -> None:
        from app.database import SessionLocal
        from app.models.job import Export
        from app.services import export_service as es

        async with SessionLocal() as session:
            exp = await session.get(Export, export.id)
            if exp:
                await es.run_export_job(session, exp, get_storage())
                await session.commit()

    import asyncio

    asyncio.get_running_loop().create_task(_run())
    return _to_out(export)


@router.get("/{export_id}", response_model=ExportOut)
async def get_export(
    export_id: str,
    ctx=Depends(require_permission("export:view")),
    db: AsyncSession = Depends(get_session),
):
    export = await export_service.get_export(db, ctx.organization.id, export_id)
    url = None
    if export.status == "COMPLETED" and export.storage_key:
        try:
            url = await export_service.export_download_url(export, get_storage())
        except Exception:  # noqa: BLE001
            url = None
    return _to_out(export, url)


@router.post("/{export_id}/download")
async def download_export(
    export_id: str,
    ctx=Depends(require_permission("export:view")),
    db: AsyncSession = Depends(get_session),
):
    export = await export_service.get_export(db, ctx.organization.id, export_id)
    url = await export_service.export_download_url(export, get_storage())
    return {"download_url": url}
