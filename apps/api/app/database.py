"""Async database engine and session factory."""
from __future__ import annotations

import uuid
from pathlib import Path

from sqlalchemy import TypeDecorator, Uuid
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class UUIDType(TypeDecorator):
    """Transparent UUID handling: accepts uuid.UUID or str on bind, returns
    uuid.UUID on result. Works on PostgreSQL (native) and SQLite (CHAR(32))."""

    impl = Uuid(as_uuid=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(str(value))

    def process_result_value(self, value, dialect):
        if value is None or isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(value)

def _ensure_dirs(url: str) -> None:
    if url.startswith("sqlite"):
        db_path = url.split("///")[-1].split("?")[0]
        parent = Path(db_path).parent
        if str(parent) not in (".", ""):
            parent.mkdir(parents=True, exist_ok=True)


_ensure_dirs(settings.database_url)

_sqlite_connect_args: dict = {}
if settings.is_sqlite:
    # Wait out transient writer locks instead of failing immediately:
    # fire-and-forget tasks (webhook delivery, exports) may briefly hold the
    # file lock while a request starts a transaction.
    _sqlite_connect_args["timeout"] = 30

engine: AsyncEngine = create_async_engine(
    settings.database_url,
    echo=settings.database_echo,
    pool_pre_ping=True,
    connect_args=_sqlite_connect_args,
)

SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    type_annotation_map: dict = {uuid.UUID: UUIDType}


async def get_session() -> AsyncSession:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create tables from metadata (used in tests / lightweight dev).

    Production uses Alembic migrations.
    """
    from app import models  # noqa: F401  (register all models)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def dispose_engine() -> None:
    await engine.dispose()
