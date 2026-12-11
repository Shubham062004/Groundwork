from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.logging import get_logger
from app.core.security import (
    generate_opaque_token,
    hash_ip_address,
    hash_password,
    hash_token,
    needs_password_rehash,
    validate_password_strength,
    verify_dummy_password,
    verify_password,
)
from app.models.session import Session
from app.models.user import User
from app.repositories.audit_repository import AuditRepository
from app.repositories.password_reset_repository import PasswordResetRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.user_repository import UserRepository
from app.services.email import EmailSender, build_email_sender

_SLIDING_TOUCH_INTERVAL = timedelta(hours=1)
logger = get_logger(__name__)


class AuthService:
    """Authentication, registration, profile updates, and session lifecycle."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        email_sender: EmailSender | None = None,
    ) -> None:
        self.db = session
        self.settings = settings
        self.users = UserRepository(session)
        self.sessions = SessionRepository(session)
        self.reset_tokens = PasswordResetRepository(session)
        self.audits = AuditRepository(session)
        self.email_sender = email_sender or build_email_sender(settings)

    async def register(
        self,
        *,
        name: str,
        email: str,
        password: str,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[User, str]:
        validate_password_strength(password)
        existing = await self.users.get_by_email(email)
        if existing is not None:
            raise ConflictError(
                code="EMAIL_ALREADY_EXISTS",
                message="An account with this email already exists",
            )

        password_hash = hash_password(password)
        try:
            user = await self.users.create(
                name=name,
                email=email,
                password_hash=password_hash,
            )
            raw_token = await self._issue_session(
                user_id=user.id,
                user_agent=user_agent,
                ip_address=ip_address,
            )
            await self.audits.record(
                user_id=user.id,
                event_type="account.registered",
                entity_type="user",
                entity_id=user.id,
            )
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise ConflictError(
                code="EMAIL_ALREADY_EXISTS",
                message="An account with this email already exists",
            ) from exc

        return user, raw_token

    async def login(
        self,
        *,
        email: str,
        password: str,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[User, str]:
        user = await self.users.get_by_email(email)
        if user is None:
            verify_dummy_password(password)
            raise UnauthorizedError(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password",
            )

        if not verify_password(user.password_hash, password):
            raise UnauthorizedError(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password",
            )

        if user.status != "active":
            raise ForbiddenError(
                code="ACCOUNT_DISABLED",
                message="This account is currently disabled",
            )

        if needs_password_rehash(user.password_hash):
            await self.users.update_password_hash(user, hash_password(password))

        raw_token = await self._issue_session(
            user_id=user.id,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        await self.audits.record(
            user_id=user.id,
            event_type="account.login",
            entity_type="user",
            entity_id=user.id,
        )
        await self.db.commit()
        return user, raw_token

    async def authenticate_session(self, raw_token: str) -> tuple[User, Session]:
        now = datetime.now(UTC)
        token_digest = hash_token(raw_token)
        record = await self.sessions.get_valid_by_token_hash(token_digest, now)
        if record is None or record.user.status != "active":
            raise UnauthorizedError(
                code="UNAUTHENTICATED",
                message="Authentication required",
            )

        if now - record.last_seen_at >= _SLIDING_TOUCH_INTERVAL:
            new_expiry = now + timedelta(days=self.settings.session_ttl_days)
            await self.sessions.touch(record, last_seen_at=now, expires_at=new_expiry)
            await self.db.commit()

        return record.user, record

    async def logout(self, raw_token: str | None) -> None:
        if not raw_token:
            return
        await self.sessions.delete_by_token_hash(hash_token(raw_token))
        await self.db.commit()

    async def logout_all(self, user_id: uuid.UUID) -> None:
        await self.sessions.delete_all_for_user(user_id)
        await self.audits.record(
            user_id=user_id,
            event_type="account.logout_all",
            entity_type="user",
            entity_id=user_id,
        )
        await self.db.commit()

    async def update_profile(self, *, user: User, name: str) -> User:
        updated = await self.users.update_name(user, name)
        await self.db.commit()
        await self.db.refresh(updated)
        return updated

    async def change_password(
        self,
        *,
        user: User,
        current_password: str,
        new_password: str,
        current_session_id: uuid.UUID,
    ) -> None:
        if not verify_password(user.password_hash, current_password):
            raise UnauthorizedError(
                code="INVALID_CURRENT_PASSWORD",
                message="Current password is incorrect",
            )
        validate_password_strength(new_password)
        new_hash = hash_password(new_password)
        await self.users.update_password_hash(user, new_hash)
        await self.sessions.delete_other_sessions_for_user(
            user_id=user.id,
            keep_session_id=current_session_id,
        )
        await self.audits.record(
            user_id=user.id,
            event_type="account.password_changed",
            entity_type="user",
            entity_id=user.id,
        )
        await self.db.commit()

    async def list_active_sessions(self, user_id: uuid.UUID) -> list[Session]:
        return await self.sessions.list_active_for_user(user_id, datetime.now(UTC))

    async def revoke_session(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> None:
        deleted = await self.sessions.delete_by_id_for_user(session_id, user_id)
        if deleted == 0:
            raise NotFoundError(
                code="SESSION_NOT_FOUND",
                message="Session not found",
            )
        await self.db.commit()

    async def request_password_reset(self, *, email: str) -> None:
        """Issue a single-use password reset token if the account exists and is active."""
        user = await self.users.get_by_email(email)
        if user is None or user.status != "active":
            return

        now = datetime.now(UTC)
        raw_token = generate_opaque_token()
        expires_at = now + timedelta(minutes=self.settings.password_reset_ttl_minutes)

        await self.reset_tokens.invalidate_unused_for_user(user.id, now)
        await self.reset_tokens.create(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=expires_at,
        )
        await self.db.commit()

        reset_url = f"{self.settings.web_url.rstrip('/')}/reset-password?token={raw_token}"
        try:
            await self.email_sender.send_password_reset(
                to_email=user.email,
                recipient_name=user.name,
                reset_url=reset_url,
                ttl_minutes=self.settings.password_reset_ttl_minutes,
            )
        except Exception as exc:
            logger.error(
                "password_reset_email_failed",
                user_id=str(user.id),
                exc_type=type(exc).__name__,
            )

    async def reset_password(self, *, raw_token: str, new_password: str) -> None:
        """Consume a valid password reset token, update password, and revoke all sessions."""
        validate_password_strength(new_password)
        now = datetime.now(UTC)
        record = await self.reset_tokens.get_valid_by_token_hash(hash_token(raw_token), now)
        if record is None or record.user.status != "active":
            raise BadRequestError(
                code="INVALID_RESET_TOKEN",
                message="This password reset link is invalid or has expired",
            )

        await self.reset_tokens.mark_used(record, now)
        await self.reset_tokens.invalidate_unused_for_user(record.user_id, now)
        await self.users.update_password_hash(record.user, hash_password(new_password))
        await self.sessions.delete_all_for_user(record.user_id)
        await self.audits.record(
            user_id=record.user_id,
            event_type="account.password_reset",
            entity_type="user",
            entity_id=record.user_id,
        )
        await self.db.commit()

    async def _issue_session(
        self,
        *,
        user_id: uuid.UUID,
        user_agent: str | None,
        ip_address: str | None,
    ) -> str:
        now = datetime.now(UTC)
        raw_token = generate_opaque_token()
        expires_at = now + timedelta(days=self.settings.session_ttl_days)
        await self.sessions.create(
            user_id=user_id,
            token_hash=hash_token(raw_token),
            expires_at=expires_at,
            last_seen_at=now,
            user_agent=user_agent,
            ip_hash=hash_ip_address(ip_address, self.settings.session_secret),
        )
        return raw_token
