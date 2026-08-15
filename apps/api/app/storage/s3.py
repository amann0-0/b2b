"""S3-compatible storage backend (MinIO / AWS S3)."""
from __future__ import annotations

import io
import logging
from typing import BinaryIO

import boto3
from botocore.client import Config as BotoConfig
from botocore.exceptions import ClientError

from app.config import settings
from app.storage.base import StorageBackend
from app.storage.local import LocalStorageBackend

log = logging.getLogger(__name__)


class S3StorageBackend(StorageBackend):
    def __init__(self) -> None:
        kwargs: dict = {}
        if settings.s3_endpoint_url:
            kwargs["endpoint_url"] = settings.s3_endpoint_url
        self._client = boto3.client(
            "s3",
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key or None,
            aws_secret_access_key=settings.s3_secret_key or None,
            config=BotoConfig(signature_version="s3v4"),
            **kwargs,
        )
        self._bucket = settings.s3_bucket

    def _ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError:
            self._client.create_bucket(Bucket=self._bucket)

    async def put(self, key: str, file: BinaryIO, content_type: str | None = None) -> None:
        self._ensure_bucket()
        extra: dict = {"ContentType": content_type} if content_type else {}
        self._client.upload_fileobj(file, self._bucket, key, ExtraArgs=extra or None)

    async def open(self, key: str) -> BinaryIO:
        data = await self.read_bytes(key)
        return io.BytesIO(data)

    async def delete(self, key: str) -> None:
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except ClientError:
            log.warning("Failed to delete S3 object %s", key)

    async def read_bytes(self, key: str) -> bytes:
        resp = self._client.get_object(Bucket=self._bucket, Key=key)
        return resp["Body"].read()

    def signed_url(self, key: str, expires_seconds: int = 3600) -> str:
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expires_seconds,
        )


_storage: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _storage
    if _storage is None:
        _storage = S3StorageBackend() if settings.storage_backend == "s3" else LocalStorageBackend()
    return _storage
