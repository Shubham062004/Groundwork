# ADR 0002: Backend Stack (FastAPI, Pydantic v2, Structured Logging)

## Status
Accepted

## Context
Groundwork requires an async-native Python HTTP API with strict schema validation, OpenAPI generation for frontend type safety, structured observability, and consistent error envelopes across all endpoints.

## Decision
Use Python 3.12+ with FastAPI, Pydantic v2, `pydantic-settings` for fail-fast configuration, `structlog` for JSON request/domain logging with sensitive-field scrubbing and `X-Request-ID` propagation, and a unified `{"error": {"code", "message", "details"}}` error response format.

## Consequences
- Request and response shapes are enforced at runtime and exported directly via OpenAPI for TypeScript type generation.
- Missing required environment variables fail immediately on application startup rather than failing lazily on first request.
- Unhandled errors and validation failures produce a predictable schema for frontend error handling.
