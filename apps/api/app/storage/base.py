from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol


class StorageError(RuntimeError):
    """Raised when an object storage operation fails."""


class StorageObjectNotFoundError(StorageError):
    """Raised when a requested storage object key does not exist."""


class Storage(Protocol):
    """Abstract durable file storage interface (local filesystem or S3-compatible)."""

    async def put_file(
        self,
        key: str,
        source_path: Path,
        *,
        content_type: str = "application/pdf",
    ) -> None:
        """Upload a local file to storage at the given object key."""
        ...

    async def put_bytes(
        self,
        key: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Write in-memory bytes to storage at the given object key."""
        ...

    def open_stream(self, key: str, *, chunk_size: int = 65536) -> AsyncIterator[bytes]:
        """Yield file chunks asynchronously for streaming responses."""
        ...

    async def download_to_path(self, key: str, dest_path: Path) -> None:
        """Copy an object from storage to a local filesystem path."""
        ...

    async def exists(self, key: str) -> bool:
        """Return True if the object key exists in storage."""
        ...

    async def delete(self, key: str) -> None:
        """Delete the object key if it exists (idempotent)."""
        ...

    async def delete_prefix(self, prefix: str) -> int:
        """Delete all objects whose key starts with prefix. Returns deleted count."""
        ...

    async def healthcheck(self) -> tuple[bool, str]:
        """Verify storage backend connectivity/writability."""
        ...
