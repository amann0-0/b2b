"""Serve locally-stored files for development (dev-only; S3 uses presigned URLs)."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.core.errors import NotFoundError
from app.storage.local import LocalStorageBackend

router = APIRouter(tags=["storage"])

_local = LocalStorageBackend()


@router.get("/storage/{file_path:path}")
async def serve_local_file(file_path: str):
    try:
        path = _local.resolve_path(file_path)
    except ValueError as exc:
        raise NotFoundError("File not found.") from exc
    if not path.is_file():
        raise NotFoundError("File not found.")
    return FileResponse(path)
