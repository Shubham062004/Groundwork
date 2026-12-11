from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class LLMMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMUsage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class LLMTextResult:
    text: str
    usage: LLMUsage
    provider: str
    model: str
    latency_ms: int


@dataclass(frozen=True)
class LLMStreamChunk:
    delta: str
    done: bool = False
    usage: LLMUsage | None = None


class LLMProviderError(RuntimeError):
    """Raised when an upstream LLM provider fails or is misconfigured."""


class LLMProvider(Protocol):
    """Unified async interface across Anthropic, OpenAI, and Ollama adapters."""

    @property
    def provider_name(self) -> str: ...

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
        """Execute a non-streaming completion request."""
        ...

    def stream(
        self,
        *,
        model: str,
        system: str,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> AsyncIterator[LLMStreamChunk]:
        """Stream text deltas and final token usage."""
        ...
