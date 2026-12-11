from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.llm_call import LLMCall
from app.repositories.base import BaseRepository


class LLMCallRepository(BaseRepository[LLMCall]):
    """Data access layer for LLM usage, cost, and latency telemetry."""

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
        estimated_cost_usd: float = 0.0,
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
            estimated_cost_usd=max(0.0, float(estimated_cost_usd)),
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

    async def get_user_usage_summary(
        self,
        *,
        user_id: uuid.UUID,
        since: datetime,
    ) -> dict[str, Any]:
        """Aggregate tokens, estimated cost, call count, and per-purpose telemetry."""
        totals_res = await self.session.execute(
            select(
                func.coalesce(func.sum(LLMCall.input_tokens), 0),
                func.coalesce(func.sum(LLMCall.output_tokens), 0),
                func.coalesce(func.sum(LLMCall.estimated_cost_usd), 0.0),
                func.count(LLMCall.id),
            ).where(
                LLMCall.user_id == user_id,
                LLMCall.created_at >= since,
                LLMCall.status == "ok",
            )
        )
        total_in, total_out, total_cost, total_calls = totals_res.one()

        grouped_res = await self.session.execute(
            select(
                LLMCall.purpose,
                func.count(LLMCall.id),
                func.coalesce(func.sum(LLMCall.input_tokens), 0),
                func.coalesce(func.sum(LLMCall.output_tokens), 0),
                func.coalesce(func.sum(LLMCall.estimated_cost_usd), 0.0),
                func.coalesce(func.avg(LLMCall.latency_ms), 0.0),
            )
            .where(
                LLMCall.user_id == user_id,
                LLMCall.created_at >= since,
                LLMCall.status == "ok",
            )
            .group_by(LLMCall.purpose)
            .order_by(
                (
                    func.coalesce(func.sum(LLMCall.input_tokens), 0)
                    + func.coalesce(func.sum(LLMCall.output_tokens), 0)
                ).desc()
            )
        )

        by_purpose: list[dict[str, Any]] = []
        for row in grouped_res.all():
            in_tok = int(row[2] or 0)
            out_tok = int(row[3] or 0)
            by_purpose.append(
                {
                    "purpose": str(row[0]),
                    "calls": int(row[1] or 0),
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "total_tokens": in_tok + out_tok,
                    "estimated_cost_usd": round(float(row[4] or 0.0), 6),
                    "avg_latency_ms": int(round(float(row[5] or 0.0))),
                }
            )

        in_sum = int(total_in or 0)
        out_sum = int(total_out or 0)
        return {
            "input_tokens": in_sum,
            "output_tokens": out_sum,
            "total_tokens": in_sum + out_sum,
            "estimated_cost_usd": round(float(total_cost or 0.0), 6),
            "call_count": int(total_calls or 0),
            "by_purpose": by_purpose,
        }
