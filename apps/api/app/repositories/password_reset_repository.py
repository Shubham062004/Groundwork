from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.password_reset_token import PasswordResetToken
from app.repositories.base import BaseRepository


class PasswordResetRepository(BaseRepository[PasswordResetToken]):
    """Data access layer for single-use password reset tokens."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def invalidate_unused_for_user(self, user_id: uuid.UUID, invalidated_at: datetime) -> None:
        await self.session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=invalidated_at)
        )

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> PasswordResetToken:
        record = PasswordResetToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_valid_by_token_hash(
        self,
        token_hash: str,
        now: datetime,
    ) -> PasswordResetToken | None:
        result = await self.session.execute(
            select(PasswordResetToken)
            .options(joinedload(PasswordResetToken.user))
            .where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
        )
        return result.scalar_one_or_none()

    async def mark_used(self, record: PasswordResetToken, used_at: datetime) -> None:
        record.used_at = used_at
        await self.session.flush()
