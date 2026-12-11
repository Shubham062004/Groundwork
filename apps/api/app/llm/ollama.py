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


class OllamaProvider:
    """Local Ollama /api/chat adapter supporting JSON format and NDJSON streaming."""

    provider_name = "ollama"

    def __init__(self, *, base_url: str, timeout_seconds: int = 120) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_seconds)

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
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
            "messages": [
                {"role": "system", "content": system},
                *[{"role": m.role, "content": m.content} for m in messages],
            ],
        }
        if json_mode:
            payload["format"] = "json"

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(f"{self._base_url}/api/chat", json=payload)
            if resp.status_code >= 400:
                raise LLMProviderError(f"Ollama error {resp.status_code}: {resp.text[:300]}")
            data = resp.json()

        text = str(data.get("message", {}).get("content", ""))
        usage = LLMUsage(
            input_tokens=int(data.get("prompt_eval_count", 0) or 0),
            output_tokens=int(data.get("eval_count", 0) or 0),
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
            "stream": True,
            "options": {"temperature": temperature, "num_predict": max_tokens},
            "messages": [
                {"role": "system", "content": system},
                *[{"role": m.role, "content": m.content} for m in messages],
            ],
        }
        input_tokens = 0
        output_tokens = 0

        async with (
            httpx.AsyncClient(timeout=self._timeout) as client,
            client.stream("POST", f"{self._base_url}/api/chat", json=payload) as resp,
        ):
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise LLMProviderError(f"Ollama stream error {resp.status_code}: {body[:300]}")

            async for line in resp.aiter_lines():
                if not line.strip():
                    continue
                chunk = json.loads(line)
                delta_text = chunk.get("message", {}).get("content")
                if delta_text:
                    yield LLMStreamChunk(delta=str(delta_text))
                if chunk.get("done"):
                    input_tokens = int(chunk.get("prompt_eval_count", 0) or 0)
                    output_tokens = int(chunk.get("eval_count", 0) or 0)

        yield LLMStreamChunk(
            delta="",
            done=True,
            usage=LLMUsage(input_tokens=input_tokens, output_tokens=output_tokens),
        )
