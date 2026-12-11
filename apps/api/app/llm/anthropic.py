from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator

import httpx

from app.llm.base import (
    LLMMessage,
    LLMProviderError,
    LLMStreamChunk,
    LLMTextResult,
    LLMUsage,
)


class AnthropicProvider:
    """Anthropic Messages API adapter supporting completion and SSE streaming."""

    provider_name = "anthropic"
    _API_URL = "https://api.anthropic.com/v1/messages"
    _API_VERSION = "2023-06-01"

    def __init__(self, *, api_key: str, timeout_seconds: int = 60) -> None:
        if not api_key:
            raise LLMProviderError("ANTHROPIC_API_KEY is not configured")
        self._api_key = api_key
        self._timeout = httpx.Timeout(timeout_seconds)

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self._api_key,
            "anthropic-version": self._API_VERSION,
            "content-type": "application/json",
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
        _ = json_mode
        started = time.perf_counter()
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": system,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(self._API_URL, headers=self._headers(), json=payload)
            if resp.status_code >= 400:
                raise LLMProviderError(f"Anthropic error {resp.status_code}: {resp.text[:300]}")
            data = resp.json()

        blocks = data.get("content", [])
        text = "\n".join(
            str(b.get("text", ""))
            for b in blocks
            if isinstance(b, dict) and b.get("type") == "text"
        )
        usage_raw = data.get("usage", {})
        usage = LLMUsage(
            input_tokens=int(usage_raw.get("input_tokens", 0)),
            output_tokens=int(usage_raw.get("output_tokens", 0)),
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
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": system,
            "stream": True,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        input_tokens = 0
        output_tokens = 0

        async with (
            httpx.AsyncClient(timeout=self._timeout) as client,
            client.stream("POST", self._API_URL, headers=self._headers(), json=payload) as resp,
        ):
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise LLMProviderError(f"Anthropic stream error {resp.status_code}: {body[:300]}")

            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                raw_data = line[6:].strip()
                if not raw_data:
                    continue
                event = json.loads(raw_data)
                event_type = event.get("type")
                if event_type == "message_start":
                    msg_usage = event.get("message", {}).get("usage", {})
                    input_tokens = int(msg_usage.get("input_tokens", input_tokens))
                elif event_type == "content_block_delta":
                    delta_obj = event.get("delta", {})
                    if delta_obj.get("type") == "text_delta":
                        text_delta = str(delta_obj.get("text", ""))
                        if text_delta:
                            yield LLMStreamChunk(delta=text_delta)
                elif event_type == "message_delta":
                    msg_usage = event.get("usage", {})
                    output_tokens = int(msg_usage.get("output_tokens", output_tokens))
                elif event_type == "error":
                    err = event.get("error", {})
                    raise LLMProviderError(str(err.get("message", "Anthropic stream error")))

        yield LLMStreamChunk(
            delta="",
            done=True,
            usage=LLMUsage(input_tokens=input_tokens, output_tokens=output_tokens),
        )
