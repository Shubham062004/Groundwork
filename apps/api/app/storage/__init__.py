from __future__ import annotations

from functools import lru_cache

from app.core.config import Settings, get_settings
from app.storage.base import Storage, StorageError, StorageObjectNotFoundError
from app.storage.local import LocalStorage
from app.storage.s3 import S3Storage


@lru_cache(maxsize=1)
def _cached_storage(
    backend: str,
    local_path: str,
    bucket_name: str,
    region: str,
    endpoint_url: str | None,
    access_key_id: str | None,
    secret_access_key: str | None,
) -> Storage:
    if backend == "s3":
        return S3Storage(
            bucket_name=bucket_name,
            region=region,
            endpoint_url=endpoint_url,
            access_key_id=access_key_id,
            secret_access_key=secret_access_key,
        )
    return LocalStorage(local_path)


def get_storage(settings: Settings | None = None) -> Storage:
    """Return the configured Storage backend instance."""
    resolved = settings or get_settings()
    return _cached_storage(
        resolved.storage_backend,
        resolved.storage_local_path,
        resolved.s3_bucket_name,
        resolved.s3_region,
        resolved.s3_endpoint_url,
        resolved.s3_access_key_id,
        resolved.s3_secret_access_key,
    )


__all__ = ["LocalStorage", "S3Storage", "Storage", "StorageError", "StorageObjectNotFoundError", "get_storage"]
