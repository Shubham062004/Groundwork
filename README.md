# Groundwork

**Source-Grounded Learning & Examination Platform**

Groundwork turns study PDFs into a private learning and assessment workspace built around **strict source traceability**. Every answer in Learn mode, every generated MCQ, and every post-exam explanation links directly back to persisted source chunks, page numbers, and verbatim quotes rather than ungrounded LLM guesses.

## Core Capabilities

- **Ingestion & Hybrid Search:** Validates uploaded PDFs (size, `%PDF-` signature, PyMuPDF check, page cap, SHA-256 deduplication), extracts native text with 300 DPI Otsu + Tesseract OCR fallback for scanned pages, normalizes headers/footers, splits into page-aware ~400-token chunks, indexes `BAAI/bge-small-en-v1.5` (384-dim `pgvector` HNSW) alongside PostgreSQL `tsvector` FTS merged with Reciprocal Rank Fusion (`k=60`), and extracts editable topic outlines.
- **Learn Mode (Grounded Chat):** Rewrites follow-up queries, streams SSE responses with `[S#]` inline citation chips that jump directly to the exact PDF page and highlighted passage in the Source Viewer, and refuses to speculate when evidence falls below threshold.
- **Exam Generation & Attempt Engine:** Plans slot allocations across selected documents/topics, generates MCQs with deterministic option/quote validation (`rapidfuzz >= 90`), cosine deduplication, and blind answer verification without position bias. Supports server-authoritative timers, offline-resilient autosave, keyboard shortcuts (`1-4`, `N`/`P`, `F`), deterministic Python scoring, and result snapshots preserved even after PDF deletion.
- **Adaptive Mastery & Analytics:** Tracks topic mastery via a recency- and difficulty-weighted Beta-Bernoulli model with conservative `"Not enough data"` thresholds, surfaced with explainable mistake evidence and targeted 70/30 weakness practice exams.
- **Production Readiness:** Argon2id passwords, HttpOnly cookie sessions + double-submit CSRF, Redis sliding-window rate limits, per-user monthly token quotas with cost telemetry, JSON export & permanent account deletion, multi-stage Docker images, Caddy TLS/security headers, and automated S3/R2 database backups.

## Architecture at a Glance

```text
groundwork/
├─ apps/
│  ├─ api/       # Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic + arq worker + RAG/LLM
│  └─ web/       # React 18 + TypeScript + Vite + Tailwind + shadcn/ui + TanStack Query
├─ infra/        # Dev & prod Docker Compose, Postgres init, Caddyfile, backup.sh
├─ docs/         # ARCHITECTURE.md, API.md, DEPLOYMENT.md, PROGRESS.md, adr/
├─ .github/      # CI workflow (ruff, mypy, eslint, tsc, vite build, docker build)
├─ Makefile      # Unified dev, migrate, lint, typecheck, build, gen-types targets
└─ .env.example  # Documented environment variable reference
```

## Prerequisites

- Python `3.12+` and [`uv`](https://docs.astral.sh/uv/)
- Node.js `22+` and [`pnpm`](https://pnpm.io/)
- Docker & Docker Compose
- Tesseract OCR (`tesseract-ocr`) when running the local worker directly outside Docker

## Local Quickstart

```bash
cp .env.example .env
# Add at least ANTHROPIC_API_KEY (or switch LLM_PROVIDER=openai / ollama) in .env

# Install workspace dependencies
uv sync --directory apps/api --dev
pnpm --dir apps/web install

# Start Postgres+pgvector, Redis, MinIO, Mailpit, run migrations, and launch API + Worker + Web
make dev
```

Once running:
- **Web App:** <http://localhost:5173>
- **API Docs (dev):** <http://localhost:8000/api/docs>
- **Mailpit UI (password reset emails in dev):** <http://localhost:8025>
- **MinIO Console:** <http://localhost:9001>

Run `make help` to view all targets (`dev`, `dev-infra`, `migrate`, `lint`, `typecheck`, `build`, `gen-types`, `clean`).

## Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [API Reference](docs/API.md)
- [Production Deployment & Backup/Restore Guide](docs/DEPLOYMENT.md)
- [Architecture Decision Records (ADRs)](docs/adr/)
- [Feature Build Checklist](docs/PROGRESS.md)
