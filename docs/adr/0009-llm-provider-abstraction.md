# ADR 0009: LLM Provider Abstraction and Tracked Usage Telemetry

## Status
Accepted

## Context
Groundwork performs both latency/cost-sensitive tasks (query rewriting, topic outlining) and reasoning-critical tasks (grounded answers, MCQ generation, blind verification), and must avoid vendor lock-in while auditing token consumption.

## Decision
Implement an `LLMProvider` protocol (`app/llm/base.py`) with async adapters for Anthropic (default), OpenAI, and Ollama (`LLM_PROVIDER`), routed through `LLMGateway` (`app/llm/gateway.py`) with `quality` (`LLM_MODEL_QUALITY`) and `fast` (`LLM_MODEL_FAST`) model tiers. Every completion and streaming invocation records tokens, latency, prompt version, and status into `llm_calls`.

## Consequences
- Swapping between cloud and local Ollama models requires only environment variables.
- Structured JSON calls validate outputs with Pydantic and automatically perform a single schema-repair retry on validation errors.
- Per-user token telemetry in `llm_calls` supports monthly quota enforcement and cost observability without extra middleware.
