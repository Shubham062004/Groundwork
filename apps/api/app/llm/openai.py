from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.llm.base import (
    LLMMessage,
    LLMProviderError,
    LLMStreamChunk,
    LLMTextResult,
    LLMUsage,
)


class OpenAIProvider:
    """OpenAI Chat Completions adapter supporting JSON mode and streaming usage."""

    provider_name = "openai"
    _API_URL = "https://api.openai.com/v1/chat/completions"

    def __init__(self, *, api_key: str, timeout_seconds: int = 60) -> None:
        if not api_key:
            raise LLMProviderError("OPENAI_API_KEY is not configured")
        self._api_key = api_key
        self._timeout = httpx.Timeout(timeout_seconds)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
    ) -> LLMTextResult:
        started = time.perf_counter()
        payload: dict[str, Any] = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                *[{"role": m.role, "content": m.content} for m in messages],
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(self._API_URL, headers=self._headers(), json=payload)
            if resp.status_code >= 400:
                raise LLMProviderError(f"OpenAI error {resp.status_code}: {resp.text[:300]}")
            data = resp.json()

        text = str(data["choices"][0]["message"]["content"] or "")
        usage_raw = data.get("usage", {})
        usage = LLMUsage(
            input_tokens=int(usage_raw.get("prompt_tokens", 0)),
            output_tokens=int(usage_raw.get("completion_tokens", 0)),
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        return LLMTextResult(
            text=text,
            usage=usage,
            provider=self.provider_name,
            model=model,
            latency_ms=latency_ms,
        )

    async def stream(
        self,
        *,
        model: str,
        system: str,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> AsyncIterator[LLMStreamChunk]:
        payload = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
            "messages": [
                {"role": "system", "content": system},
                *[{"role": m.role, "content": m.content} for m in messages],
            ],
        }
        input_tokens = 0
        output_tokens = 0

        async with (
            httpx.AsyncClient(timeout=self._timeout) as client,
            client.stream("POST", self._API_URL, headers=self._headers(), json=payload) as resp,
        ):
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise LLMProviderError(f"OpenAI stream error {resp.status_code}: {body[:300]}")

            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                raw_data = line[6:].strip()
                if not raw_data or raw_data == "[DONE]":
                    continue
                chunk = json.loads(raw_data)
                usage_raw = chunk.get("usage")
                if isinstance(usage_raw, dict):
                    input_tokens = int(usage_raw.get("prompt_tokens", input_tokens))
                    output_tokens = int(usage_raw.get("completion_tokens", output_tokens))
                choices = chunk.get("choices", [])
                if choices:
                    delta_text = choices[0].get("delta", {}).get("content")
                    if delta_text:
                        yield LLMStreamChunk(delta=str(delta_text))

        yield LLMStreamChunk(
            delta="",
            done=True,
            usage=LLMUsage(input_tokens=input_tokens, output_tokens=output_tokens),
        )
