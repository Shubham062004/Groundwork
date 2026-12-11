from __future__ import annotations

from typing import Any

from arq import cron

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.engine import dispose_engine
from app.workers.jobs import (
    delete_document_assets,
    finalize_overdue_attempts,
    generate_exam,
    heartbeat,
    process_document,
    recompute_user_mastery,
    record_worker_heartbeat,
)
from app.workers.queue import get_arq_redis_settings

logger = get_logger(__name__)


async def on_startup(ctx: dict[str, Any]) -> None:
    """Initialize structured logging and emit initial worker heartbeat."""
    settings = get_settings()
    configure_logging(settings.log_level)
    await record_worker_heartbeat(ctx)
    logger.info("worker_started", environment=settings.app_env)


async def on_shutdown(_ctx: dict[str, Any]) -> None:
    """Dispose database pool cleanly when the arq worker exits."""
    await dispose_engine()
    logger.info("worker_stopped")


class WorkerSettings:
    """arq WorkerSettings entrypoint referenced by `arq app.workers.settings.WorkerSettings`."""

    functions = [process_document, delete_document_assets, generate_exam, recompute_user_mastery]
    cron_jobs = [
        cron(heartbeat, second={0, 30}),
        cron(finalize_overdue_attempts, second={0}),
    ]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = get_arq_redis_settings()
    max_jobs = 4
    job_timeout = 900
    keep_result = 3600
    max_tries = 3
