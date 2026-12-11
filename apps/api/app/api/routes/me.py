from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Body, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import _clear_auth_cookies
from app.core.config import Settings, get_settings
from app.core.deps import AuthContext, get_auth_context, get_current_user, get_db, require_csrf
from app.models.user import User
from app.repositories.audit_repository import AuditRepository
from app.repositories.llm_call_repository import LLMCallRepository
from app.schemas.auth import (
    AuditEventResponse,
    ChangePasswordRequest,
    DeleteAccountRequest,
    SessionInfoResponse,
    UpdateProfileRequest,
    UserResponse,
    UserUsageResponse,
)
from app.llm import LLMGateway
from app.services.account_service import AccountService
from app.services.auth_service import AuthService
from app.storage import get_storage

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


@router.get("/audit-events", response_model=list[AuditEventResponse])
async def list_audit_events(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AuditEventResponse]:
    """List recent security and workspace audit events for the current user."""
    events = await AuditRepository(db).list_for_user(user_id=user.id, limit=50)
    return [AuditEventResponse.model_validate(ev) for ev in events]


@router.get("/usage", response_model=UserUsageResponse)
async def get_usage_telemetry(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserUsageResponse:
    """Return monthly LLM token budget consumption and cost telemetry for the user."""
    month_start, month_end, _ = LLMGateway.current_month_window()
    summary = await LLMCallRepository(db).get_user_usage_summary(
        user_id=user.id,
        since=month_start,
    )
    limit = settings.user_monthly_token_limit
    used = int(summary["total_tokens"])
    remaining = max(0, limit - used) if limit > 0 else None
    usage_pct = round(min(100.0, (used / limit) * 100.0), 2) if limit > 0 else 0.0
    return UserUsageResponse(
        period_start=month_start,
        period_end=month_end,
        token_limit=limit,
        tokens_used=used,
        tokens_remaining=remaining,
        usage_percent=usage_pct,
        input_tokens=int(summary["input_tokens"]),
        output_tokens=int(summary["output_tokens"]),
        estimated_cost_usd=float(summary["estimated_cost_usd"]),
        call_count=int(summary["call_count"]),
        by_purpose=summary["by_purpose"],
    )


@router.get("/export")
async def export_account_data(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Export all user-owned data as a downloadable JSON archive."""
    service = AccountService(db, get_storage(settings))
    archive = await service.export_user_data(user=user)
    payload = json.dumps(archive, indent=2, default=str)
    return Response(
        content=payload,
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="groundwork-export.json"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_account(
    response: Response,
    payload: DeleteAccountRequest | None = Body(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Hard-delete the authenticated account, all owned records, and stored PDF files."""
    service = AccountService(db, get_storage(settings))
    await service.delete_account(
        user=user,
        confirm_password=payload.password if payload else None,
    )
    _clear_auth_cookies(response, settings=settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
