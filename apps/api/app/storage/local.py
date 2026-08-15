"""Local filesystem storage backend for development."""
from __future__ import annotations

from pathlib import Path
from typing import BinaryIO

from app.config import settings
from app.storage.base import StorageBackend


def _resolve(key: str) -> Path:
    root = Path(settings.storage_local_dir)
    # Prevent path traversal
    full = (root / key).resolve()
    if not str(full).startswith(str(root.resolve())):
        raise ValueError("Invalid storage key")
    return full


class LocalStorageBackend(StorageBackend):
    async def put(self, key: str, file: BinaryIO, content_type: str | None = None) -> None:
        path = _resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as out:
            while True:
                chunk = file.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)

    async def open(self, key: str) -> BinaryIO:
        return open(_resolve(key), "rb")

    async def delete(self, key: str) -> None:
        path = _resolve(key)
        if path.exists():
            path.unlink()

    async def read_bytes(self, key: str) -> bytes:
        with open(_resolve(key), "rb") as f:
            return f.read()

    def resolve_path(self, key: str) -> Path:
        return _resolve(key)

    def signed_url(self, key: str, expires_seconds: int = 3600) -> str:
        return f"/storage/{key}"
