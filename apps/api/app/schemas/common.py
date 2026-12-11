from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    """Standardized error payload body."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Standardized error envelope returned by all API error responses."""

    error: ErrorBody


class DependencyCheck(BaseModel):
    """Health status for a single infrastructure or worker dependency."""

    status: Literal["ok", "degraded", "error"]
    latency_ms: float | None = None
    detail: str | None = None


class HealthResponse(BaseModel):
    """System health report across API dependencies."""

    status: Literal["ok", "degraded", "error"]
    service: str
    environment: str
    timestamp: datetime
    checks: dict[str, DependencyCheck]
