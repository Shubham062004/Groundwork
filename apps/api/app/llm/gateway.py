from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Literal, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import RateLimitError
from app.db.session import session_scope
from app.llm.anthropic import AnthropicProvider
from app.llm.base import (
    LLMMessage,
    LLMProvider,
    LLMProviderError,
    LLMStreamChunk,
    LLMTextResult,
    LLMUsage,
)
from app.llm.ollama import OllamaProvider
from app.llm.openai import OpenAIProvider
from app.llm.pricing import estimate_llm_cost_usd
from app.repositories.llm_call_repository import LLMCallRepository

ModelTier = Literal["quality", "fast"]
T = TypeVar("T", bound=BaseModel)


def build_llm_provider(settings: Settings | None = None) -> LLMProvider:
    """Instantiate the configured LLMProvider adapter."""
    resolved = settings or get_settings()
    if resolved.llm_provider == "anthropic":
        return AnthropicProvider(
            api_key=resolved.anthropic_api_key or "",
            timeout_seconds=resolved.llm_timeout_seconds,
        )
    if resolved.llm_provider == "openai":
        return OpenAIProvider(
            api_key=resolved.openai_api_key or "",
            timeout_seconds=resolved.llm_timeout_seconds,
        )
    return OllamaProvider(
        base_url=resolved.ollama_base_url,
        timeout_seconds=max(resolved.llm_timeout_seconds, 120),
    )


def has_llm_credentials(settings: Settings) -> bool:
    """Return True if the active LLM provider has credentials or local endpoint configured."""
    if settings.llm_provider == "anthropic":
        return bool(settings.anthropic_api_key)
    if settings.llm_provider == "openai":
        return bool(settings.openai_api_key)
    return bool(settings.ollama_base_url)


def extract_json_payload(raw_text: str) -> str:
    """Extract JSON object text from markdown code fences or surrounding prose."""
    stripped = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\}|\[.*\])\s*```", stripped, re.DOTALL)
    if fence_match:
        return fence_match.group(1)
    first_obj = stripped.find("{")
    last_obj = stripped.rfind("}")
    if first_obj != -1 and last_obj != -1 and last_obj > first_obj:
        return stripped[first_obj : last_obj + 1]
    return stripped


class LLMGateway:
    """Tracked LLM gateway enforcing provider abstraction, model tiers, and llm_calls logging."""

    def __init__(self, settings: Settings | None = None, provider: LLMProvider | None = None) -> None:
        self.settings = settings or get_settings()
        self._provider = provider

    def _get_provider(self) -> LLMProvider:
        if self._provider is None:
            self._provider = build_llm_provider(self.settings)
        return self._provider

    def resolve_model(self, tier: ModelTier) -> str:
        """Resolve configured model identifier for quality or fast tier."""
        return (
            self.settings.llm_model_quality
            if tier == "quality"
            else self.settings.llm_model_fast
        )

    @staticmethod
    def current_month_window(now: datetime | None = None) -> tuple[datetime, datetime, int]:
        """Return (month_start_utc, next_month_start_utc, seconds_until_reset)."""
        ref = now or datetime.now(UTC)
        month_start = ref.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if month_start.month == 12:
            next_reset = month_start.replace(year=month_start.year + 1, month=1)
        else:
            next_reset = month_start.replace(month=month_start.month + 1)
        retry_after = max(60, int((next_reset - ref).total_seconds()))
        return month_start, next_reset, retry_after

    async def ensure_within_budget(
        self,
        *,
        user_id: uuid.UUID,
        purpose: str = "preflight",
        record_violation: bool = True,
    ) -> None:
        """Raise 429 TOKEN_BUDGET_EXCEEDED if the user's monthly token cap is exhausted."""
        limit = self.settings.user_monthly_token_limit
        if limit <= 0:
            return

        month_start, next_reset, retry_after = self.current_month_window()
        async with session_scope() as session:
            repo = LLMCallRepository(session)
            in_tokens, out_tokens = await repo.sum_user_tokens_since(
                user_id=user_id,
                since=month_start,
            )
            used_tokens = in_tokens + out_tokens
            if used_tokens >= limit:
                if record_violation:
                    await repo.create_record(
                        user_id=user_id,
                        purpose=purpose,
                        provider=self.settings.llm_provider,
                        model=self.resolve_model("quality"),
                        prompt_version="budget_guard",
                        input_tokens=0,
                        output_tokens=0,
                        estimated_cost_usd=0.0,
                        latency_ms=0,
                        status="rate_limited",
                        error=f"Monthly token limit {limit} reached ({used_tokens} used)",
                    )
                raise RateLimitError(
                    code="TOKEN_BUDGET_EXCEEDED",
                    message=(
                        f"Monthly AI token budget of {limit:,} tokens has been reached "
                        f"({used_tokens:,} used). Quota resets on {next_reset.date().isoformat()}."
                    ),
                    retry_after_seconds=retry_after,
                    details={
                        "token_limit": limit,
                        "tokens_used": used_tokens,
                        "resets_at": next_reset.isoformat(),
                    },
                )

    async def _record_call(
        self,
        *,
        user_id: uuid.UUID,
        purpose: str,
        model: str,
        prompt_version: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: int,
        status: str,
        error: str | None = None,
    ) -> None:
        estimated_cost = estimate_llm_cost_usd(
            provider=self.settings.llm_provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        async with session_scope() as session:
            repo = LLMCallRepository(session)
            await repo.create_record(
                user_id=user_id,
                purpose=purpose,
                provider=self.settings.llm_provider,
                model=model,
                prompt_version=prompt_version,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=estimated_cost,
                latency_ms=latency_ms,
                status=status,
                error=error,
            )

    async def complete_text(
        self,
        *,
        user_id: uuid.UUID,
        purpose: str,
        prompt_version: str,
        tier: ModelTier,
        system: str,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
    ) -> LLMTextResult:
        """Execute a tracked non-streaming LLM completion and record telemetry in llm_calls."""
        await self.ensure_within_budget(user_id=user_id, purpose=purpose, record_violation=True)
        model = self.resolve_model(tier)
        started = time.perf_counter()
        try:
            provider = self._get_provider()
            result = await provider.complete(
                model=model,
                system=system,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=json_mode,
            )
            await self._record_call(
                user_id=user_id,
                purpose=purpose,
                model=model,
                prompt_version=prompt_version,
                input_tokens=result.usage.input_tokens,
                output_tokens=result.usage.output_tokens,
                latency_ms=result.latency_ms,
                status="ok",
            )
            return result
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            await self._record_call(
                user_id=user_id,
                purpose=purpose,
                model=model,
                prompt_version=prompt_version,
                input_tokens=0,
                output_tokens=0,
                latency_ms=elapsed_ms,
                status="error",
                error=str(exc),
            )
            raise

    async def complete_structured(
        self,
        *,
        user_id: uuid.UUID,
        purpose: str,
        prompt_version: str,
        tier: ModelTier,
        system: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.1,
        max_tokens: int = 2400,
    ) -> tuple[T, LLMTextResult]:
        """Execute a tracked structured JSON completion validated against a Pydantic schema."""
        schema_hint = json.dumps(response_model.model_json_schema())
        augmented_system = (
            f"{system}\n\n"
            f"Respond ONLY with valid JSON conforming to this JSON Schema:\n{schema_hint}"
        )
        messages = [LLMMessage(role="user", content=user_prompt)]
        result = await self.complete_text(
            user_id=user_id,
            purpose=purpose,
            prompt_version=prompt_version,
            tier=tier,
            system=augmented_system,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=True,
        )
        try:
            parsed = json.loads(extract_json_payload(result.text))
            return response_model.model_validate(parsed), result
        except (json.JSONDecodeError, ValidationError) as first_exc:
            # Perform one targeted repair attempt with the validation error message.
            repair_messages = [
                LLMMessage(role="user", content=user_prompt),
                LLMMessage(role="assistant", content=result.text),
                LLMMessage(
                    role="user",
                    content=(
                        f"Your previous JSON output failed schema validation: {first_exc}. "
                        "Output ONLY corrected valid JSON matching the schema."
                    ),
                ),
            ]
            repaired = await self.complete_text(
                user_id=user_id,
                purpose=f"{purpose}_repair",
                prompt_version=prompt_version,
                tier=tier,
                system=augmented_system,
                messages=repair_messages,
                temperature=0.0,
                max_tokens=max_tokens,
                json_mode=True,
            )
            try:
                parsed = json.loads(extract_json_payload(repaired.text))
                return response_model.model_validate(parsed), repaired
            except (json.JSONDecodeError, ValidationError) as second_exc:
                raise LLMProviderError(
                    f"LLM failed structured JSON validation: {second_exc}"
                ) from second_exc

    async def stream_text(
        self,
        *,
        user_id: uuid.UUID,
        purpose: str,
        prompt_version: str,
        tier: ModelTier,
        system: str,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> AsyncIterator[LLMStreamChunk]:
        """Stream text chunks while recording final token usage and latency in llm_calls."""
        await self.ensure_within_budget(user_id=user_id, purpose=purpose, record_violation=True)
        model = self.resolve_model(tier)
        started = time.perf_counter()
        usage = LLMUsage()
        status = "ok"
        error_msg: str | None = None

        try:
            provider = self._get_provider()
            async for chunk in provider.stream(
                model=model,
                system=system,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            ):
                if chunk.usage is not None:
                    usage = chunk.usage
                yield chunk
        except Exception as exc:
            status = "error"
            error_msg = str(exc)
            raise
        finally:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            await self._record_call(
                user_id=user_id,
                purpose=purpose,
                model=model,
                prompt_version=prompt_version,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                latency_ms=elapsed_ms,
                status=status,
                error=error_msg,
            )
