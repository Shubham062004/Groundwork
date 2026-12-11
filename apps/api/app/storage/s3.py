from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from app.storage.base import StorageError, StorageObjectNotFoundError


class S3Storage:
    """S3-compatible object storage backend (MinIO, Cloudflare R2, AWS S3)."""

    def __init__(
        self,
        *,
        bucket_name: str,
        region: str,
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
    ) -> None:
        self.bucket_name = bucket_name
        self._client: Any = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            config=BotoConfig(s3={"addressing_style": "path"}),
        )

    @staticmethod
    def _normalize_key(key: str) -> str:
        normalized = key.lstrip("/").replace("\\", "/")
        if not normalized or ".." in Path(normalized).parts:
            raise StorageError(f"Invalid storage key: {key!r}")
        return normalized

    @staticmethod
    def _is_not_found(exc: ClientError) -> bool:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        return code in {"404", "NoSuchKey", "NotFound"}

    async def put_file(
        self,
        key: str,
        source_path: Path,
        *,
        content_type: str = "application/pdf",
    ) -> None:
        norm_key = self._normalize_key(key)
        await asyncio.to_thread(
            self._client.upload_file,
            str(source_path),
            self.bucket_name,
            norm_key,
            ExtraArgs={"ContentType": content_type},
        )

    async def put_bytes(
        self,
        key: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> None:
        norm_key = self._normalize_key(key)
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self.bucket_name,
            Key=norm_key,
            Body=data,
            ContentType=content_type,
        )

    async def open_stream(self, key: str, *, chunk_size: int = 65536) -> AsyncIterator[bytes]:
        norm_key = self._normalize_key(key)
        try:
            response = await asyncio.to_thread(
                self._client.get_object,
                Bucket=self.bucket_name,
                Key=norm_key,
            )
        except ClientError as exc:
            if self._is_not_found(exc):
                raise StorageObjectNotFoundError(f"Storage object not found: {key}") from exc
            raise StorageError(f"S3 get_object failed: {exc}") from exc

        body = response["Body"]
        try:
            while True:
                chunk: bytes = await asyncio.to_thread(body.read, chunk_size)
                if not chunk:
                    break
                yield chunk
        finally:
            await asyncio.to_thread(body.close)

    async def download_to_path(self, key: str, dest_path: Path) -> None:
        norm_key = self._normalize_key(key)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            await asyncio.to_thread(
                self._client.download_file,
                self.bucket_name,
                norm_key,
                str(dest_path),
            )
        except ClientError as exc:
            if self._is_not_found(exc):
                raise StorageObjectNotFoundError(f"Storage object not found: {key}") from exc
            raise StorageError(f"S3 download_file failed: {exc}") from exc

    async def exists(self, key: str) -> bool:
        norm_key = self._normalize_key(key)
        try:
            await asyncio.to_thread(
                self._client.head_object,
                Bucket=self.bucket_name,
                Key=norm_key,
            )
            return True
        except ClientError as exc:
            if self._is_not_found(exc):
                return False
            raise StorageError(f"S3 head_object failed: {exc}") from exc

    async def delete(self, key: str) -> None:
        norm_key = self._normalize_key(key)
        await asyncio.to_thread(
            self._client.delete_object,
            Bucket=self.bucket_name,
            Key=norm_key,
        )

    async def delete_prefix(self, prefix: str) -> int:
        norm_prefix = self._normalize_key(prefix)

        def _delete_all() -> int:
            deleted = 0
            paginator = self._client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket_name, Prefix=norm_prefix):
                objects = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
                if objects:
                    self._client.delete_objects(
                        Bucket=self.bucket_name,
                        Delete={"Objects": objects},
                    )
                    deleted += len(objects)
            return deleted

        return await asyncio.to_thread(_delete_all)

    async def healthcheck(self) -> tuple[bool, str]:
        try:
            await asyncio.to_thread(self._client.head_bucket, Bucket=self.bucket_name)
            return True, f"s3:{self.bucket_name}"
        except Exception as exc:
            return False, type(exc).__name__
