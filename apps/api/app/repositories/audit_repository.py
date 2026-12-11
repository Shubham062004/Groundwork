from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_event import AuditEvent
from app.repositories.base import BaseRepository


class AuditRepository(BaseRepository[AuditEvent]):
    """Data access layer for user-scoped AuditEvents."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def record(
        self,
        *,
        user_id: uuid.UUID,
        event_type: str,
        entity_type: str,
        entity_id: uuid.UUID | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            user_id=user_id,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata_json=metadata_json,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def list_for_user(
        self,
        *,
        user_id: uuid.UUID,
        limit: int = 100,
    ) -> list[AuditEvent]:
        res = await self.session.execute(
            select(AuditEvent)
            .where(AuditEvent.user_id == user_id)
            .order_by(AuditEvent.created_at.desc())
            .limit(limit)
        )
        return list(res.scalars().all())
