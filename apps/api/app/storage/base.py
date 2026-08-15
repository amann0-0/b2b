"""Object storage abstraction. Raw uploads live here, never in PostgreSQL."""
from __future__ import annotations

from typing import BinaryIO


class StorageBackend:
    async def put(self, key: str, file: BinaryIO, content_type: str | None = None) -> None:
        raise NotImplementedError

    async def open(self, key: str) -> BinaryIO:
        raise NotImplementedError

    async def delete(self, key: str) -> None:
        raise NotImplementedError

    async def read_bytes(self, key: str) -> bytes:
        raise NotImplementedError

    def signed_url(self, key: str, expires_seconds: int = 3600) -> str:
        raise NotImplementedError
