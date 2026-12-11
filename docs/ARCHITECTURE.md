# Groundwork Architecture Overview

Groundwork is a source-grounded learning and examination workspace built as a modular monorepo (`apps/api`, `apps/web`, `infra/`, `docs/`). Its primary invariant is **evidence traceability**: every study chat claim, exam question, and explanation resolves to persisted source chunks, page numbers, and verbatim quotes rather than unverified model memory.

## 1. High-Level Topology

```mermaid
flowchart LR
  Browser["Browser (React 18 SPA)"] -->|HTTPS / Same-Origin| Caddy["Caddy (Static Web + /api Proxy + TLS)"]
  Caddy -->|/api/v1/* + SSE| API["FastAPI API (apps/api)"]
  API -->|SQLAlchemy Async| PG[("PostgreSQL 16 + pgvector")]
  API -->|Rate Limits + arq Enqueue| Redis[("Redis 7")]
  API -->|Presigned / Stream Storage| S3[("Local Disk / S3 / R2")]
  Redis -->|Job Queue + Cron| Worker["arq Worker (apps/api)"]
  Worker --> PG
  Worker --> S3
  API -->|Chats + Query Rewrite| LLM["LLMProvider (Anthropic / OpenAI / Ollama)"]
  Worker -->|Topics + MCQ Gen/Verify| LLM
```

## 2. Backend Layering & Ownership Invariant

The backend (`apps/api/app/`) strictly enforces a four-tier flow:

1. **Routes** (`api/routes/`): validate payloads, authenticate via `get_current_user` / `get_auth_context`, enforce CSRF (`require_csrf`) and Redis rate limits, and call services.
2. **Services** (`services/`): orchestrate domain workflows, job enqueueing, SSE streaming, scoring, and audit events.
3. **Repositories** (`repositories/`): own all database queries and **always filter by `user_id`**. Missing or cross-tenant records map uniformly to HTTP `404` (`NotFoundError`) so resource existence is never leaked.
4. **Models** (`models/`): SQLAlchemy 2.0 async declarative models with UUIDv7 primary keys (`core/ids.py`) and UTC `created_at` / `updated_at` timestamps (`db/mixins.py`).

## 3. Core Subsystem Flows

### 3.1 Document Ingestion Pipeline (`workers/jobs.py` -> `process_document`)
- **Upload validation (`services/document_service.py`):** streams multipart uploads up to `MAX_UPLOAD_MB` (default 50 MB), checks `.pdf` extension, MIME type, `%PDF-` magic header, PyMuPDF structure (rejects encrypted/corrupt files), `MAX_PAGES` (500), and per-user active SHA-256 uniqueness (`409` on duplicate).
- **Stage progression:** `validating -> extracting -> ocr -> chunking -> embedding -> topics -> indexing -> done`, persisted in `processing_jobs` with timings in `metrics_json`.
- **Extraction & OCR fallback (`rag/extraction.py`, `rag/ocr.py`):** uses PyMuPDF `get_text("text", sort=True)` per page; pages with `< 50` meaningful characters or dominant image coverage render at 300 DPI grayscale with Otsu thresholding through Tesseract (`--oem 1 --psm 3`) under a per-page timeout. Pages with mean OCR confidence `< 60` flag an OCR warning on the document.
- **Normalization & chunking (`rag/normalize.py`, `rag/chunking.py`):** fixes hyphenated line breaks, strips repeated headers/footers appearing on `> 60%` of pages, and splits into ~400-token chunks with 60-token overlap while preserving `page_start` / `page_end`.
- **Embeddings & indexing (`rag/embeddings.py`, `rag/vector_store.py`):** embeds chunks with normalized `BAAI/bge-small-en-v1.5` (384-dim) vectors and stores rows idempotently in `chunks` (HNSW cosine index + PostgreSQL generated `tsvector` GIN index).
- **Topic extraction (`rag/topics.py`):** summarizes headings and representative chunks using `LLM_MODEL_FAST`, generating 5-20 topics whose embeddings assign `chunks.topic_id`.

### 3.2 Hybrid Retrieval & Learn Mode (`rag/retrieval.py`, `services/chat_service.py`)
- Follow-up chat messages rewrite queries using the last 6 messages (`LLM_MODEL_FAST`).
- Retrieval executes pgvector cosine top-20 and `websearch_to_tsquery` top-20 concurrently over ready user-owned documents, filters weak vector similarities below `RETRIEVAL_MIN_SIMILARITY` (default 0.35), and merges with Reciprocal Rank Fusion (`k=60`, top 6).
- Zero surviving chunks trigger an immediate `insufficient_evidence` SSE turn without calling the answer LLM.
- Prompt injection defense isolates source chunks inside `<source id="S#">...</source>` blocks with untrusted-data rules, disables LLM tools, and resolves `[S#]` citations strictly against retrieved chunk metadata.

### 3.3 Verified Exam Generation, Attempts & Adaptive Mastery
- **Exam planner & generator (`rag/exam_planner.py`, `rag/mcq_generator.py`):** allocates slots proportionally by topic (or by weakness score in practice mode), generates MCQs in batches of 5 (`LLM_MODEL_QUALITY`), validates 4 distinct options + matching `supporting_quote` (`rapidfuzz.partial_ratio >= 90`) + duplicate prompt check (`< 0.92` cosine), verifies each item blindly without the key (`MCQ_VERIFY_V1`), retries failed slots up to 2 rounds, and shuffles option keys server-side.
- **Attempts (`services/attempt_service.py`):** enforces one active attempt per `(exam, user)`, server-authoritative `deadline_at` (+10s save grace period, plus 1-minute `finalize_overdue_attempts` cron), idempotent answer upserts, and deterministic Python scoring. Question sources retain `supporting_quote` snapshots and page ranges (`ON DELETE SET NULL`) if a PDF is deleted later.
- **Mastery & recommendations (`services/mastery.py`, `services/recommendation_service.py`):** applies a recency-weighted (`0.5^(age_days/30)`) and difficulty-weighted Beta-Bernoulli update, holds topics with `< 5` answers or `< 2` attempts at `"Not enough data"`, ranks up to 3 active `"Needs revision"` recommendations, and constructs 70/30 practice exams prioritizing previously unseen chunks.

## 4. Security & Telemetry
- **Auth:** Argon2id password hashes, opaque random session tokens (SHA-256 stored in `sessions`, HttpOnly/SameSite=Lax `gw_session` cookie), double-submit `gw_csrf` / `X-CSRF-Token`, Redis sliding-window rate limits, and single-use 30-minute hashed password reset tokens.
- **Deletion policy:** document deletion soft-deletes first, then asynchronously removes object storage files and hard-deletes pages, chunks/vectors, and topics while keeping exam snapshots intact. Account deletion hard-deletes all user-owned database rows and stored files.
- **Telemetry:** structured `structlog` JSON logs correlated via `X-Request-ID`, `llm_calls` token/latency/`estimated_cost_usd` tracking, `USER_MONTHLY_TOKEN_LIMIT` quota enforcement (`429 TOKEN_BUDGET_EXCEEDED`), security `audit_events`, `/api/v1/health` checks, and optional Sentry DSN hooks.
