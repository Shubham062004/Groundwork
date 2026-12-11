# Groundwork Build Progress

Checklist matching Section 20 of the build specification. Commit hashes are recorded as each subsequent feature lands (and for #44 in the release commit).

## Phase 0: Foundation
- [x] 1. `chore: initialize monorepo with tooling, Makefile, editorconfig and README skeleton` (`d7eb781`)
- [x] 2. `chore(infra): add dev docker compose for postgres+pgvector, redis, minio and mailpit` (`ee53a69`)
- [x] 3. `feat(api): FastAPI app factory with settings, structured logging, request IDs, error handling and health check` (`5f8e214`)
- [x] 4. `feat(api): async SQLAlchemy setup, base models and Alembic baseline migration` (`0298705`)
- [x] 5. `feat(web): Vite React TS scaffold with Tailwind, shadcn/ui, design tokens, fonts and theme switching` (`e5791d2`)
- [x] 6. `feat(web): app shell with router, responsive sidebar/bottom nav, layouts, API client and query provider` (`7c1cf5d`)

## Phase 1: Accounts
- [x] 7. `feat(api): users and sessions with Argon2id, cookie sessions, CSRF and auth routes` (`c9d8b05`)
- [x] 8. `feat(api): Redis-backed rate limiting for auth and expensive endpoints` (`97276f2`)
- [x] 9. `feat(api): password reset flow with email sender abstraction` (`6b2a7b7`)
- [x] 10. `feat(web): login, register, forgot/reset password pages and protected routes` (`fd27dd4`)

## Phase 2: Documents and ingestion
- [x] 11. `feat(api): storage abstraction with local and S3-compatible backends` (`00f84e9`)
- [x] 12. `feat(api): secure streaming PDF upload with validation and duplicate detection` (`5d8696e`)
- [x] 13. `feat(worker): arq worker, processing job model and stage/progress tracking` (`3454cdc`)
- [x] 14. `feat(rag): page-level PyMuPDF extraction with Tesseract OCR fallback` (`d7dd6af`)
- [x] 15. `feat(rag): text normalization and page-aware chunking` (`561b306`)
- [x] 16. `feat(rag): embedding service and pgvector + full-text indexing` (`1a3ba48`)
- [x] 17. `feat(rag): automatic topic outline extraction and chunk-topic assignment` (`38489f5`)
- [x] 18. `feat(api): document list, detail, status, file streaming, retry, rename and delete` (`bc2013d`)
- [x] 19. `feat(web): upload zone, live processing stepper and document library` (`435b22a`)
- [x] 20. `feat(web): document detail page with metadata, warnings, timeline and topic editor` (`fb05340`)

## Phase 3: Learn mode
- [x] 21. `feat(llm): provider abstraction with Anthropic, OpenAI and Ollama adapters and usage tracking` (`bde6faf`)
- [x] 22. `feat(rag): hybrid retrieval with ownership filters, RRF and evidence threshold` (`a4a821e`)
- [x] 23. `feat(api): chat sessions with streamed grounded answers and validated citations` (`26410ac`)
- [x] 24. `feat(web): source viewer drawer/sheet with PDF page jump and excerpt highlight` (`a0e6a28`)
- [x] 25. `feat(web): chat interface with streaming, citation chips, scope selector and evidence states` (`31c37ad`)
- [x] 26. `feat(web): home workspace combining upload, document status and learning actions` (`b7e1910`)

## Phase 4: Exams
- [x] 27. `feat(api): exam and question models with generation job planning` (`c8cb615`)
- [x] 28. `feat(rag): MCQ generation with deterministic validation, blind verification and dedupe` (`74a7459`)
- [x] 29. `feat(api): exam preview, question removal/regeneration and immutable publishing` (`488aa11`)
- [x] 30. `feat(web): exam centre, creation wizard, generation progress and preview` (`565fe53`)
- [x] 31. `feat(api): attempts with server-authoritative timer, autosave and expiry handling` (`52c50b4`)
- [x] 32. `feat(api): deterministic scoring and result endpoint with source snapshots` (`522f594`)
- [x] 33. `feat(web): distraction-free exam attempt with palette, timer, autosave and keyboard shortcuts` (`f14ff4e`)
- [x] 34. `feat(web): result review with answer explanations, source viewer and topic breakdown` (`b1ce861`)

## Phase 5: Adaptive learning
- [x] 35. `feat(api): topic mastery computation and progress endpoints` (`16e114f`)
- [x] 36. `feat(api): evidence-based recommendations and targeted practice exam generation` (`20cc9c3`)
- [x] 37. `feat(web): progress page with mastery cards, trends and topic evidence detail` (`3e809c0`)
- [x] 38. `feat(web): dashboard with continue-learning, next step and recent activity` (`7cffa44`)

## Phase 6: Account and production readiness
- [x] 39. `feat(api): account data export, account deletion and audit events` (`9c33741`)
- [x] 40. `feat(web): settings page for profile, password, sessions, theme and data controls` (`229d612`)
- [x] 41. `feat(api): per-user LLM token budget and cost telemetry` (`c8aab1f`)
- [x] 42. `chore(deploy): production Dockerfiles, Caddy config, prod compose and backup script` (`237093c`)
- [x] 43. `ci: lint, type-check and build workflow` (`a7a0e5c`)
- [x] 44. `docs: README, architecture overview, ADRs, API reference and deployment guide` (`0a53bdc`)
