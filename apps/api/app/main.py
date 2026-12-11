from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import sentry_sdk
import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.ids import generate_request_id
from app.core.logging import configure_logging, get_logger
from app.core.redis import close_redis_client
from app.db.engine import dispose_engine
from app.workers.queue import close_arq_pool

logger = get_logger(__name__)


def _init_sentry(settings: Settings) -> None:
    if settings.sentry_dsn:
        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.app_env,
            traces_sample_rate=0.1,
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)
    _init_sentry(resolved_settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "api_starting",
            app_name=resolved_settings.app_name,
            environment=resolved_settings.app_env,
        )
        yield
        await close_arq_pool()
        await close_redis_client()
        await dispose_engine()
        logger.info("api_stopped")

    application = FastAPI(
        title=f"{resolved_settings.app_name} API",
        version="0.1.0",
        docs_url="/api/docs" if not resolved_settings.is_production else None,
        redoc_url="/api/redoc" if not resolved_settings.is_production else None,
        openapi_url="/api/openapi.json" if not resolved_settings.is_production else None,
        lifespan=lifespan,
    )

    if resolved_settings.cors_allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=resolved_settings.cors_allowed_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Request-ID"],
        )

    @application.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        request_id = incoming_id if 8 <= len(incoming_id) <= 64 else generate_request_id()
        request.state.request_id = request_id
        request.state.user_id = None

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            route = request.scope.get("route")
            route_path = getattr(route, "path", request.url.path)
            user_id = getattr(request.state, "user_id", None)
            logger.info(
                "request_completed",
                method=request.method,
                route=route_path,
                status_code=status_code,
                duration_ms=duration_ms,
                user_id=str(user_id) if user_id is not None else None,
            )
            structlog.contextvars.clear_contextvars()

    register_exception_handlers(application)
    application.include_router(api_router)
    return application


app = create_app()
