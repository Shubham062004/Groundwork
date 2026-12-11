# Groundwork API Reference

Base prefix: `/api/v1` (proxied same-origin by Vite in dev and Caddy in production).

## Conventions

- **Authentication:** cookie `gw_session` (HttpOnly, SameSite=Lax, Secure in production). All mutating (`POST`, `PUT`, `PATCH`, `DELETE`) cookie-authenticated requests must include `X-CSRF-Token` matching cookie `gw_csrf` (obtain via `GET /api/v1/auth/csrf` or login/register).
- **Error envelope:** every error returns JSON:
  ```json
  {
    "error": {
      "code": "DOCUMENT_NOT_FOUND",
      "message": "Document not found",
      "details": {}
    }
  }
  ```
- **Ownership privacy:** resources owned by another user return `404 Not Found` rather than `403 Forbidden`.
- **Pagination:** list endpoints (`documents`, `chat/sessions`, `exams`) use cursor pagination (`?cursor=<opaque>&limit=<n>`).
- **Rate limits & budgets:** rate-limited endpoints and exceeded `USER_MONTHLY_TOKEN_LIMIT` quotas return `429 Too Many Requests` with `Retry-After` headers.

---

## System

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/health` | Public | Checks PostgreSQL, Redis, configured storage backend, and worker heartbeat staleness. Returns `200` (`ok`/`degraded`) or `503` when core storage/DB/Redis fails. |

## Authentication (`/auth`)

| Method | Path | Auth & Protections | Description |
|---|---|---|---|
| `GET` | `/api/v1/auth/csrf` | Public | Ensures and returns `csrf_token` while setting `gw_csrf`. |
| `POST` | `/api/v1/auth/register` | Public, IP rate limit (3/min) | Create student account, start session cookies, record audit event. |
| `POST` | `/api/v1/auth/login` | Public, IP+email rate limit (5/min) | Verify Argon2id password and set `gw_session` + `gw_csrf`. |
| `POST` | `/api/v1/auth/logout` | Session + CSRF | Revoke current session and clear cookies. |
| `POST` | `/api/v1/auth/logout-all` | Session + CSRF | Revoke all active sessions for the current user. |
| `POST` | `/api/v1/auth/password/forgot` | Public, IP rate limit | Send password reset email if account exists (uniform `200` response). |
| `POST` | `/api/v1/auth/password/reset` | Public, IP rate limit | Redeem single-use 30-min reset token and invalidate prior sessions. |

## Account (`/me`)

| Method | Path | Auth & Protections | Description |
|---|---|---|---|
| `GET` | `/api/v1/me` | Session | Get current user profile (`id`, `name`, `email`, `role`, `status`, timestamps). |
| `PATCH` | `/api/v1/me` | Session + CSRF | Update profile display name. |
| `PUT` | `/api/v1/me/password` | Session + CSRF | Verify current password, update hash, revoke other sessions. |
| `GET` | `/api/v1/me/sessions` | Session | List active sessions (`user_agent`, `last_seen_at`, `expires_at`, `is_current`). |
| `DELETE` | `/api/v1/me/sessions/{session_id}` | Session + CSRF | Revoke a specific active session owned by the user. |
| `GET` | `/api/v1/me/audit-events` | Session | List recent account and security audit events (`limit 50`). |
| `GET` | `/api/v1/me/usage` | Session | Monthly LLM token budget utilization, estimated USD cost, and breakdown by `purpose`. |
| `GET` | `/api/v1/me/export` | Session | Stream downloadable JSON archive (`groundwork-export.json`) of all user data. |
| `DELETE` | `/api/v1/me` | Session + CSRF | Password-confirmed permanent deletion of account, DB records, and stored PDFs. |

## Documents & Topics

| Method | Path | Auth & Protections | Description |
|---|---|---|---|
| `POST` | `/api/v1/documents` | Session + CSRF + 10/hr rate limit | Multipart PDF upload; streams & validates size, magic bytes, PyMuPDF structure, page cap, SHA-256 dedupe (`409` on duplicate), enqueues `process_document`, returns `202`. |
| `GET` | `/api/v1/documents` | Session | Cursor-paginated list of non-deleted documents with latest job state. |
| `GET` | `/api/v1/documents/{document_id}` | Session | Document details, chunk/topic counts, and processing job history. |
| `GET` | `/api/v1/documents/{document_id}/status` | Session | Lightweight status/progress payload for polling (`uploaded`, `processing`, `ready`, `failed`). |
| `GET` | `/api/v1/documents/{document_id}/file` | Session | Stream PDF with `Content-Disposition: inline` and `X-Content-Type-Options: nosniff`. |
| `GET` | `/api/v1/documents/{document_id}/pages/{page_number}` | Session | Extracted page text, extraction method (`native`/`ocr`), and OCR confidence. |
| `POST` | `/api/v1/documents/{document_id}/retry` | Session + CSRF | Reset failed document and re-enqueue `process_document`. |
| `PATCH` | `/api/v1/documents/{document_id}` | Session + CSRF | Rename document title. |
| `DELETE` | `/api/v1/documents/{document_id}` | Session + CSRF | Soft-delete immediately and enqueue async asset/chunk/topic purge (`204`). |
| `GET` | `/api/v1/documents/{document_id}/topics` | Session | Ordered topic outline and assigned chunk counts for a document. |
| `PATCH` | `/api/v1/topics/{topic_id}` | Session + CSRF | Rename or reorder a user topic (`source` becomes `'user'`). |
| `POST` | `/api/v1/topics/merge` | Session + CSRF | Merge `source_topic_id` chunks into `target_topic_id` and delete source topic. |
| `DELETE` | `/api/v1/topics/{topic_id}` | Session + CSRF | Unassign topic from chunks (`topic_id = NULL`) and delete topic (`204`). |

## Learn Mode Chat (`/chat`)

| Method | Path | Auth & Protections | Description |
|---|---|---|---|
| `POST` | `/api/v1/chat/sessions` | Session + CSRF | Create chat session scoped to optional ready `document_ids`. |
| `GET` | `/api/v1/chat/sessions` | Session | Cursor-paginated chat sessions. |
| `GET` | `/api/v1/chat/sessions/{session_id}` | Session | Chat session with message history, validated citations, and topic starter questions. |
| `PATCH` | `/api/v1/chat/sessions/{session_id}` | Session + CSRF | Rename session or update selected `document_ids` scope. |
| `DELETE` | `/api/v1/chat/sessions/{session_id}` | Session + CSRF | Delete chat session and messages (`204`). |
| `POST` | `/api/v1/chat/sessions/{session_id}/messages` | Session + CSRF + 30/min rate limit + Token Budget | Submit question and stream SSE reply (`text/event-stream`). |

**SSE event stream (`POST /api/v1/chat/sessions/{session_id}/messages`):**
- `meta`: retrieval diagnostics, rewritten query, `sufficient_evidence`, pre-fetched source labels/pages
- `token`: `{ "delta": "..." }` streamed token chunks
- `citations`: `{ "citations": [ ... ] }` validated `[S#]` chunk citations with <=300 char excerpts
- `done`: persisted assistant `ChatMessageResponse`
- `error`: `{ "code": "...", "message": "..." }` if provider unavailable or token quota exceeded mid-stream

## Exams & Attempts

| Method | Path | Auth & Protections | Description |
|---|---|---|---|
| `POST` | `/api/v1/exams` | Session + CSRF + 10/hr rate limit + Token Budget | Validate source chunks and enqueue `generate_exam` (`202`). |
| `GET` | `/api/v1/exams` | Session | Cursor-paginated exams list. |
| `GET` | `/api/v1/exams/{exam_id}` | Session | Exam detail, generation report, source snapshots, and questions (answer key omitted pre-submit). |
| `GET` | `/api/v1/exams/{exam_id}/status` | Session | Lightweight generation progress status for polling. |
| `DELETE` | `/api/v1/exams/{exam_id}/questions/{question_id}` | Session + CSRF | Remove a question while exam is `draft` (must leave >= 1 question). |
| `POST` | `/api/v1/exams/{exam_id}/questions/{question_id}/regenerate` | Session + CSRF + Token Budget | Replace a draft question slot using an unused chunk + blind verification. |
| `POST` | `/api/v1/exams/{exam_id}/publish` | Session + CSRF | Freeze `draft` exam as immutable `published` and increment version. |
| `DELETE` | `/api/v1/exams/{exam_id}` | Session + CSRF | Delete exam (`204`). |
| `POST` | `/api/v1/exams/{exam_id}/attempts` | Session + CSRF | Start an attempt on a published exam or resume existing `in_progress` attempt. |
| `GET` | `/api/v1/attempts/{attempt_id}` | Session | Attempt state with server `remaining_seconds` countdown, questions (no keys), and saved answers. |
| `PUT` | `/api/v1/attempts/{attempt_id}/answers/{question_id}` | Session + CSRF | Idempotently autosave selected option, `flagged`, and `time_spent_ms` (rejects past deadline + 10s grace). |
| `GET` | `/api/v1/exams/{exam_id}/attempts` | Session | Attempt history summaries for an exam. |
| `POST` | `/api/v1/attempts/{attempt_id}/submit` | Session + CSRF | Finalize attempt, score deterministically in Python, enqueue mastery recompute, return full `AttemptResultResponse`. |
| `GET` | `/api/v1/attempts/{attempt_id}/result` | Session | Per-question review with student choice, correct key, explanation, source snapshots, topic breakdown, and previous attempt delta. |

## Progress & Recommendations

| Method | Path | Auth & Protections | Description |
|---|---|---|---|
| `GET` | `/api/v1/progress/overview` | Session | Dashboard summary: stats, single highest-priority `next_step`, score trend, active recommendations, and recent items. |
| `GET` | `/api/v1/progress/topics` | Session | Per-topic Weighted Beta-Bernoulli mastery list (`alpha`, `beta`, `mastery`, `label`, `trend_delta`). |
| `GET` | `/api/v1/progress/topics/{topic_id}` | Session | Topic mastery detail, recent mistake questions with sources, and top review passages. |
| `GET` | `/api/v1/recommendations` | Session | List recommendations (auto-refreshes top 3 `"Needs revision"` topics). |
| `POST` | `/api/v1/recommendations/{recommendation_id}/dismiss` | Session + CSRF | Mark an active recommendation as dismissed. |
| `POST` | `/api/v1/recommendations/{recommendation_id}/practice` | Session + CSRF + Token Budget | Generate a targeted 5-10 question practice exam (70% weak topic novel chunks, 30% mixed review). |
