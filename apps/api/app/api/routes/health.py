"""Health and readiness endpoints."""
from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.config import settings
from app.database import engine

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    return {"status": "ok", "app": "dataqualify-api", "env": settings.app_env}


@router.get("/ready")
async def ready():
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    return {"status": "ready" if db_ok else "not_ready", "database": "ok" if db_ok else "error"}
