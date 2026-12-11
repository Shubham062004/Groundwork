from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.llm_call import LLMCall
from app.repositories.base import BaseRepository


class LLMCallRepository(BaseRepository[LLMCall]):
    """Data access layer for LLM usage and latency telemetry."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def create_record(
        self,
        *,
        user_id: uuid.UUID,
        purpose: str,
        provider: str,
        model: str,
        prompt_version: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: int,
        status: str,
        error: str | None = None,
    ) -> LLMCall:
        record = LLMCall(
            user_id=user_id,
            purpose=purpose,
            provider=provider,
            model=model,
            prompt_version=prompt_version,
            input_tokens=max(0, input_tokens),
            output_tokens=max(0, output_tokens),
            latency_ms=max(0, latency_ms),
            status=status,
            error=error[:1000] if error else None,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def sum_user_tokens_since(
        self,
        *,
        user_id: uuid.UUID,
        since: datetime,
    ) -> tuple[int, int]:
        result = await self.session.execute(
            select(
                func.coalesce(func.sum(LLMCall.input_tokens), 0),
                func.coalesce(func.sum(LLMCall.output_tokens), 0),
            ).where(
                LLMCall.user_id == user_id,
                LLMCall.created_at >= since,
                LLMCall.status == "ok",
            )
        )
        row = result.one()
        return int(row[0] or 0), int(row[1] or 0)
