from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    constant_time_compare,
)
from app.db.session import get_db
from app.models.session import Session
from app.models.user import User
from app.services.auth_service import AuthService


@dataclass(frozen=True)
class AuthContext:
    """Authenticated user and their active server-side session."""

    user: User
    session: Session


def get_client_ip(request: Request) -> str | None:
    """Extract client IP address honoring X-Forwarded-For from reverse proxy."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client is not None:
        return request.client.host
    return None


async def get_auth_context(
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Validate the gw_session cookie and return the authenticated user and session."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise UnauthorizedError(
            code="UNAUTHENTICATED",
            message="Authentication required",
        )
    service = AuthService(db, settings)
    user, session = await service.authenticate_session(raw_token)
    request.state.user_id = user.id
    return AuthContext(user=user, session=session)


async def get_current_user(auth: AuthContext = Depends(get_auth_context)) -> User:
    """FastAPI dependency returning the authenticated User."""
    return auth.user


async def require_csrf(request: Request) -> None:
    """Enforce double-submit CSRF validation for state-changing requests."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)
    if not cookie_token or not header_token or not constant_time_compare(cookie_token, header_token):
        raise ForbiddenError(
            code="CSRF_INVALID",
            message="Missing or invalid CSRF token",
        )


__all__ = [
    "AuthContext",
    "Settings",
    "get_auth_context",
    "get_client_ip",
    "get_current_user",
    "get_db",
    "get_settings",
    "require_csrf",
]
