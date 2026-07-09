"""S3-compatible object storage abstraction."""

from __future__ import annotations

import hashlib
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from app.core.config import Settings


class ObjectStorage(ABC):
    """Abstract object storage interface."""

    @abstractmethod
    async def check_connection(self) -> bool:
        """Check connection / read-write readiness to the storage backend."""

    @abstractmethod
    async def put_object(
        self,
        key: str,
        data: bytes | BinaryIO,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Store an object and return its storage key."""

    @abstractmethod
    async def get_object(self, key: str) -> bytes:
        """Retrieve object bytes by key."""

    @abstractmethod
    async def delete_object(self, key: str) -> None:
        """Delete an object by key."""

    @abstractmethod
    async def generate_signed_url(self, key: str, expiry_seconds: int | None = None) -> str:
        """Generate a time-limited signed URL for private access."""

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if object exists."""


class LocalObjectStorage(ObjectStorage):
    """Filesystem-backed storage for local development."""

    def __init__(self, base_path: Path, default_expiry_seconds: int = 3600) -> None:
        self._base_path = base_path
        self._base_path.mkdir(parents=True, exist_ok=True)
        self._default_expiry_seconds = default_expiry_seconds
        self._tokens: dict[str, tuple[str, datetime]] = {}

    def _resolve_path(self, key: str) -> Path:
        safe_key = key.lstrip("/").replace("..", "")
        path = self._base_path / safe_key
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    async def put_object(
        self,
        key: str,
        data: bytes | BinaryIO,
        content_type: str = "application/octet-stream",
    ) -> str:
        path = self._resolve_path(key)
        content = data if isinstance(data, bytes) else data.read()
        path.write_bytes(content)
        return key

    async def get_object(self, key: str) -> bytes:
        path = self._resolve_path(key)
        if not path.exists():
            msg = f"Object not found: {key}"
            raise FileNotFoundError(msg)
        return path.read_bytes()

    async def delete_object(self, key: str) -> None:
        path = self._resolve_path(key)
        if path.exists():
            path.unlink()

    async def generate_signed_url(self, key: str, expiry_seconds: int | None = None) -> str:
        if not await self.exists(key):
            msg = f"Object not found: {key}"
            raise FileNotFoundError(msg)

        expiry = expiry_seconds or self._default_expiry_seconds
        token = hashlib.sha256(f"{key}:{uuid.uuid4()}".encode()).hexdigest()
        expires_at = datetime.now(UTC) + timedelta(seconds=expiry)
        self._tokens[token] = (key, expires_at)

        return f"file://local-signed/{token}?expires={expires_at.isoformat()}"

    async def exists(self, key: str) -> bool:
        return self._resolve_path(key).exists()

    async def check_connection(self) -> bool:
        try:
            self._base_path.mkdir(parents=True, exist_ok=True)
            temp_file = self._base_path / f".healthcheck-{uuid.uuid4()}"
            temp_file.write_text("ok")
            temp_file.unlink()
            return True
        except Exception:
            return False


class S3ObjectStorage(ObjectStorage):
    """S3-compatible storage using boto3."""

    def __init__(self, settings: Settings) -> None:
        import boto3

        self._bucket = settings.storage_bucket
        self._default_expiry = settings.signed_url_expiry_seconds
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
        )

    async def put_object(
        self,
        key: str,
        data: bytes | BinaryIO,
        content_type: str = "application/octet-stream",
    ) -> str:
        body = data if isinstance(data, bytes) else data.read()
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=body,
            ContentType=content_type,
        )
        return key

    async def get_object(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        body: bytes = response["Body"].read()
        return body

    async def delete_object(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=key)

    async def generate_signed_url(self, key: str, expiry_seconds: int | None = None) -> str:
        expiry = expiry_seconds or self._default_expiry
        url: str = self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expiry,
        )
        return url

    async def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except self._client.exceptions.ClientError:
            return False

    async def check_connection(self) -> bool:
        import anyio

        try:
            await anyio.to_thread.run_sync(lambda: self._client.head_bucket(Bucket=self._bucket))
            return True
        except Exception:
            return False


def create_object_storage(settings: Settings) -> ObjectStorage:
    """Factory for object storage backend."""
    if settings.storage_backend == "s3":
        return S3ObjectStorage(settings)
    return LocalObjectStorage(
        base_path=Path(settings.storage_local_path),
        default_expiry_seconds=settings.signed_url_expiry_seconds,
    )
