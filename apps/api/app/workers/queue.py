from __future__ import annotations

from arq import ArqRedis, create_pool
from arq.connections import RedisSettings

from app.core.config import get_settings

_arq_pool: ArqRedis | None = None


def get_arq_redis_settings() -> RedisSettings:
    """Build arq RedisSettings from the configured REDIS_URL."""
    return RedisSettings.from_dsn(get_settings().redis_url)


async def get_arq_pool() -> ArqRedis:
    """Return a shared arq Redis connection pool for enqueueing jobs."""
    global _arq_pool
    if _arq_pool is None:
        _arq_pool = await create_pool(get_arq_redis_settings())
    return _arq_pool


async def close_arq_pool() -> None:
    """Close the shared arq Redis pool cleanly on API shutdown."""
    global _arq_pool
    if _arq_pool is not None:
        await _arq_pool.aclose()
        _arq_pool = None


async def enqueue_job(function_name: str, *args: object) -> str | None:
    """Enqueue an arq background job and return its Redis job ID."""
    pool = await get_arq_pool()
    job = await pool.enqueue_job(function_name, *args)
    return job.job_id if job is not None else None
