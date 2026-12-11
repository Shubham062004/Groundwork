# ADR 0007: Async Background Jobs with Redis and arq

## Status
Accepted

## Context
PDF extraction, OCR, embedding generation, and multi-step MCQ exam generation with blind verification take seconds to minutes and exceed safe HTTP request timeouts.

## Decision
Use Redis with `arq` for async background job execution (`app/workers/`), tracking durable stage/progress/timing state in PostgreSQL (`processing_jobs` and `exams`) and writing a periodic worker heartbeat to Redis for `/api/v1/health`.

## Consequences
- Long-running CPU/LLM work executes outside FastAPI's HTTP request cycle and survives API restarts.
- Workers reuse the same async SQLAlchemy models, `Storage`, `Embedder`, and `LLMProvider` modules as the API.
- Job progress and stage timings are queryable via SQL for live UI steppers and observability.
