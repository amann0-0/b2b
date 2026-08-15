"""DataQualify API application entrypoint."""
from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.routes.health import router as health_router
from app.config import settings
from app.core.errors import register_exception_handlers
from app.logging_setup import setup_logging

log = logging.getLogger("app.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()

    # In lightweight dev (SQLite) create tables from metadata.
    # Production uses Alembic migrations.
    if settings.is_sqlite:
        from app.database import init_db

        await init_db()
        log.warning("SQLite dev mode: tables created from metadata (use PostgreSQL in production).")
        from app.scripts.seed import seed_if_needed

        await seed_if_needed()
    else:
        log.info("Using PostgreSQL — run `alembic upgrade head` for migrations.")
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="DataQualify API",
        version="0.1.0",
        description="Data qualification and preprocessing platform API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        return response

    @app.get("/")
    async def root():
        return {"service": "dataqualify-api", "docs": "/docs", "health": "/health"}

    app.include_router(api_router)
    app.include_router(health_router)

    if settings.storage_backend == "local":
        from app.api.routes.storage import router as local_storage_router

        app.include_router(local_storage_router)

    return app


app = create_app()
