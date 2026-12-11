from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.session import Session
from app.repositories.base import BaseRepository


class SessionRepository(BaseRepository[Session]):
    """Data access layer for server-side authentication sessions."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
        last_seen_at: datetime,
        user_agent: str | None,
        ip_hash: str | None,
    ) -> Session:
        record = Session(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            last_seen_at=last_seen_at,
            user_agent=user_agent[:512] if user_agent else None,
            ip_hash=ip_hash,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_valid_by_token_hash(self, token_hash: str, now: datetime) -> Session | None:
        result = await self.session.execute(
            select(Session)
            .options(joinedload(Session.user))
            .where(Session.token_hash == token_hash, Session.expires_at > now)
        )
        return result.scalar_one_or_none()

    async def list_active_for_user(self, user_id: uuid.UUID, now: datetime) -> list[Session]:
        result = await self.session.execute(
            select(Session)
            .where(Session.user_id == user_id, Session.expires_at > now)
            .order_by(Session.last_seen_at.desc())
        )
        return list(result.scalars().all())

    async def touch(self, record: Session, *, last_seen_at: datetime, expires_at: datetime) -> None:
        record.last_seen_at = last_seen_at
        record.expires_at = expires_at
        await self.session.flush()

    async def delete_by_token_hash(self, token_hash: str) -> None:
        await self.session.execute(delete(Session).where(Session.token_hash == token_hash))

    async def delete_by_id_for_user(self, session_id: uuid.UUID, user_id: uuid.UUID) -> int:
        result = await self.session.execute(
            delete(Session).where(Session.id == session_id, Session.user_id == user_id)
        )
        return int(result.rowcount or 0)

    async def delete_other_sessions_for_user(
        self,
        *,
        user_id: uuid.UUID,
        keep_session_id: uuid.UUID,
    ) -> None:
        await self.session.execute(
            delete(Session).where(Session.user_id == user_id, Session.id != keep_session_id)
        )

    async def delete_all_for_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(delete(Session).where(Session.user_id == user_id))
