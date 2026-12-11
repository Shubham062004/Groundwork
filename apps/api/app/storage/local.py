from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

from app.storage.base import StorageError, StorageObjectNotFoundError


class LocalStorage:
    """Local filesystem storage backend for development and single-host setups."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, key: str) -> Path:
        normalized = key.lstrip("/").replace("\\", "/")
        if not normalized or ".." in Path(normalized).parts:
            raise StorageError(f"Invalid storage key: {key!r}")
        target = (self.root_dir / normalized).resolve()
        if not target.is_relative_to(self.root_dir):
            raise StorageError(f"Storage key escapes root directory: {key!r}")
        return target

    async def put_file(
        self,
        key: str,
        source_path: Path,
        *,
        content_type: str = "application/pdf",
    ) -> None:
        _ = content_type
        target = self._resolve_key(key)

        def _copy() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".tmp_")
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "wb") as dst, source_path.open("rb") as src:
                    shutil.copyfileobj(src, dst, length=1024 * 64)
                os.replace(tmp_path, target)
            except Exception:
                tmp_path.unlink(missing_ok=True)
                raise

        await asyncio.to_thread(_copy)

    async def put_bytes(
        self,
        key: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> None:
        _ = content_type
        target = self._resolve_key(key)

        def _write() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".tmp_")
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "wb") as dst:
                    dst.write(data)
                os.replace(tmp_path, target)
            except Exception:
                tmp_path.unlink(missing_ok=True)
                raise

        await asyncio.to_thread(_write)

    async def open_stream(self, key: str, *, chunk_size: int = 65536) -> AsyncIterator[bytes]:
        target = self._resolve_key(key)
        if not await asyncio.to_thread(target.is_file):
            raise StorageObjectNotFoundError(f"Storage object not found: {key}")

        with target.open("rb") as handle:
            while True:
                chunk = await asyncio.to_thread(handle.read, chunk_size)
                if not chunk:
                    break
                yield chunk

    async def download_to_path(self, key: str, dest_path: Path) -> None:
        target = self._resolve_key(key)

        def _copy() -> None:
            if not target.is_file():
                raise StorageObjectNotFoundError(f"Storage object not found: {key}")
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target, dest_path)

        await asyncio.to_thread(_copy)

    async def exists(self, key: str) -> bool:
        target = self._resolve_key(key)
        return await asyncio.to_thread(target.is_file)

    async def delete(self, key: str) -> None:
        target = self._resolve_key(key)

        def _remove() -> None:
            target.unlink(missing_ok=True)

        await asyncio.to_thread(_remove)

    async def delete_prefix(self, prefix: str) -> int:
        normalized = prefix.strip("/").replace("\\", "/")
        if not normalized:
            raise StorageError("Refusing to delete empty storage prefix")
        target = self._resolve_key(normalized)

        def _remove_tree() -> int:
            if target.is_file():
                target.unlink(missing_ok=True)
                return 1
            if not target.is_dir():
                return 0
            count = sum(1 for item in target.rglob("*") if item.is_file())
            shutil.rmtree(target, ignore_errors=True)
            return count

        return await asyncio.to_thread(_remove_tree)

    async def healthcheck(self) -> tuple[bool, str]:
        def _probe() -> tuple[bool, str]:
            self.root_dir.mkdir(parents=True, exist_ok=True)
            probe = self.root_dir / ".healthcheck"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return True, "local"

        try:
            return await asyncio.to_thread(_probe)
        except Exception as exc:
            return False, type(exc).__name__
