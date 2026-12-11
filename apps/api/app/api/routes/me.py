from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.deps import AuthContext, get_auth_context, get_current_user, get_db, require_csrf
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    SessionInfoResponse,
    UpdateProfileRequest,
    UserResponse,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/me", tags=["account"])


@router.get("", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_user)) -> UserResponse:
    """Return the currently authenticated user's profile."""
    return UserResponse.model_validate(user)


@router.patch(
    "",
    response_model=UserResponse,
    dependencies=[Depends(require_csrf)],
)
async def update_me(
    payload: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserResponse:
    """Update the authenticated user's profile."""
    service = AuthService(db, settings)
    updated = await service.update_profile(user=user, name=payload.name)
    return UserResponse.model_validate(updated)


@router.put(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def change_password(
    payload: ChangePasswordRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Verify current password, update password hash, and revoke other sessions."""
    service = AuthService(db, settings)
    await service.change_password(
        user=auth.user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        current_session_id=auth.session.id,
    )


@router.get("/sessions", response_model=list[SessionInfoResponse])
async def list_sessions(
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[SessionInfoResponse]:
    """List active non-expired sessions for the current user."""
    service = AuthService(db, settings)
    sessions = await service.list_active_sessions(auth.user.id)
    return [
        SessionInfoResponse(
            id=item.id,
            user_agent=item.user_agent,
            last_seen_at=item.last_seen_at,
            expires_at=item.expires_at,
            created_at=item.created_at,
            is_current=item.id == auth.session.id,
        )
        for item in sessions
    ]


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def revoke_session(
    session_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Revoke one active session owned by the current user."""
    service = AuthService(db, settings)
    await service.revoke_session(user_id=auth.user.id, session_id=session_id)
