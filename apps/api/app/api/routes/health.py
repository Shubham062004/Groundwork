from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import asyncpg
import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.schemas.common import DependencyCheck, HealthResponse

router = APIRouter()
logger = get_logger(__name__)

WORKER_HEARTBEAT_KEY = "groundwork:worker:heartbeat"


def _to_asyncpg_dsn(database_url: str) -> str:
    """Convert SQLAlchemy asyncpg URL to a plain postgresql:// DSN for raw asyncpg."""
    return database_url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def _check_db(settings: Settings) -> DependencyCheck:
    started = time.perf_counter()
    conn = None
    try:
        conn = await asyncio.wait_for(
            asyncpg.connect(_to_asyncpg_dsn(settings.database_url)),
            timeout=2.0,
        )
        await asyncio.wait_for(conn.fetchval("SELECT 1"), timeout=2.0)
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        return DependencyCheck(status="ok", latency_ms=elapsed)
    except Exception as exc:
        logger.warning("health_db_check_failed", exc_type=type(exc).__name__)
        return DependencyCheck(status="error", detail=type(exc).__name__)
    finally:
        if conn is not None:
            await conn.close()


async def _check_redis(settings: Settings) -> tuple[DependencyCheck, DependencyCheck]:
    started = time.perf_counter()
    client: aioredis.Redis = aioredis.Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=2.0,
        socket_timeout=2.0,
    )
    try:
        await client.ping()
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        redis_check = DependencyCheck(status="ok", latency_ms=elapsed)

        heartbeat_raw = await client.get(WORKER_HEARTBEAT_KEY)
        if heartbeat_raw is None:
            worker_check = DependencyCheck(
                status="degraded",
                detail="No worker heartbeat recorded yet",
            )
        else:
            try:
                heartbeat_ts = float(
                    heartbeat_raw.decode("utf-8")
                    if isinstance(heartbeat_raw, bytes)
                    else str(heartbeat_raw)
                )
                age_seconds = max(0.0, time.time() - heartbeat_ts)
                if age_seconds <= settings.health_worker_stale_seconds:
                    worker_check = DependencyCheck(
                        status="ok",
                        detail=f"Last heartbeat {age_seconds:.1f}s ago",
                    )
                else:
                    worker_check = DependencyCheck(
                        status="degraded",
                        detail=f"Worker heartbeat stale ({age_seconds:.0f}s ago)",
                    )
            except ValueError:
                worker_check = DependencyCheck(
                    status="degraded",
                    detail="Malformed worker heartbeat value",
                )

        return redis_check, worker_check
    except Exception as exc:
        logger.warning("health_redis_check_failed", exc_type=type(exc).__name__)
        return (
            DependencyCheck(status="error", detail=type(exc).__name__),
            DependencyCheck(status="error", detail="Redis unavailable"),
        )
    finally:
        await client.aclose()


async def _check_storage(settings: Settings) -> DependencyCheck:
    started = time.perf_counter()
    if settings.storage_backend == "local":
        try:
            root = Path(settings.storage_local_path)
            root.mkdir(parents=True, exist_ok=True)
            probe = root / ".healthcheck"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            elapsed = round((time.perf_counter() - started) * 1000, 2)
            return DependencyCheck(status="ok", latency_ms=elapsed, detail="local")
        except Exception as exc:
            logger.warning("health_storage_check_failed", exc_type=type(exc).__name__)
            return DependencyCheck(status="error", detail=type(exc).__name__)

    if not settings.s3_bucket_name or not settings.s3_access_key_id:
        return DependencyCheck(status="error", detail="S3 storage credentials incomplete")

    elapsed = round((time.perf_counter() - started) * 1000, 2)
    return DependencyCheck(status="ok", latency_ms=elapsed, detail=f"s3:{settings.s3_bucket_name}")


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check system health across database, Redis, storage, and worker",
)
async def health_check(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Return dependency health checks for database, Redis, storage, and arq worker."""
    db_check, (redis_check, worker_check), storage_check = await asyncio.gather(
        _check_db(settings),
        _check_redis(settings),
        _check_storage(settings),
    )

    checks = {
        "db": db_check,
        "redis": redis_check,
        "storage": storage_check,
        "worker": worker_check,
    }

    overall: Literal["ok", "degraded", "error"] = "ok"
    if db_check.status == "error" or redis_check.status == "error":
        overall = "error"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif any(check.status != "ok" for check in checks.values()):
        overall = "degraded"

    return HealthResponse(
        status=overall,
        service=settings.app_name,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
        checks=checks,
    )
