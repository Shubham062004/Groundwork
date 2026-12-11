from __future__ import annotations

import json
import re
from typing import TypeVar

import httpx
from pydantic import BaseModel

from app.core.config import Settings

T = TypeVar("T", bound=BaseModel)


def has_llm_credentials(settings: Settings) -> bool:
    """Return True if the active LLM provider has credentials or local endpoint configured."""
    if settings.llm_provider == "anthropic":
        return bool(settings.anthropic_api_key)
    if settings.llm_provider == "openai":
        return bool(settings.openai_api_key)
    return bool(settings.ollama_base_url)


def _extract_json_block(raw_text: str) -> str:
    stripped = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", stripped, re.DOTALL)
    if fence_match:
        return fence_match.group(1)
    first_brace = stripped.find("{")
    last_brace = stripped.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        return stripped[first_brace : last_brace + 1]
    return stripped


async def generate_fast_structured_json(
    settings: Settings,
    *,
    system_prompt: str,
    user_prompt: str,
    response_model: type[T],
) -> T:
    """Call LLM_MODEL_FAST via configured provider and validate structured JSON output."""
    timeout = httpx.Timeout(settings.llm_timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout) as client:
        if settings.llm_provider == "anthropic":
            if not settings.anthropic_api_key:
                raise RuntimeError("ANTHROPIC_API_KEY is not configured")
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.anthropic_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": settings.llm_model_fast,
                    "max_tokens": 1800,
                    "temperature": 0.1,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            blocks = data.get("content", [])
            raw_text = "\n".join(
                str(block.get("text", ""))
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "text"
            )
        elif settings.llm_provider == "openai":
            if not settings.openai_api_key:
                raise RuntimeError("OPENAI_API_KEY is not configured")
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.llm_model_fast,
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            raw_text = str(data["choices"][0]["message"]["content"])
        else:
            base = settings.ollama_base_url.rstrip("/")
            resp = await client.post(
                f"{base}/api/chat",
                json={
                    "model": settings.llm_model_fast,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.1},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            raw_text = str(data["message"]["content"])

    parsed = json.loads(_extract_json_block(raw_text))
    return response_model.model_validate(parsed)
