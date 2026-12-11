from __future__ import annotations

from functools import lru_cache

import redis.asyncio as aioredis

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_redis_client() -> aioredis.Redis:
    """Return a singleton async Redis client configured from settings."""
    settings = get_settings()
    return aioredis.Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=2.0,
        socket_timeout=2.0,
        decode_responses=False,
    )


async def close_redis_client() -> None:
    """Close the shared async Redis client pool on shutdown."""
    if get_redis_client.cache_info().currsize > 0:
        client = get_redis_client()
        await client.aclose()
        get_redis_client.cache_clear()
