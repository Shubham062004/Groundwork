# Groundwork

**Source-Grounded Learning & Examination Platform**

Groundwork turns study PDFs into a private learning and assessment workspace with strict source traceability. Every chat answer, generated exam question, and explanation links back to stored source chunks and page numbers rather than ungrounded model assertions.

## Repository Structure

```text
groundwork/
├─ apps/
│  ├─ api/       # FastAPI backend, arq worker, SQLAlchemy models, RAG & LLM pipelines
│  └─ web/       # React 18 + TypeScript + Vite SPA
├─ infra/        # Local & production Docker Compose, Caddy, backup scripts
├─ docs/         # Architecture, ADRs, API reference, deployment guide, progress
├─ Makefile      # Unified development, migration, lint, typecheck, and build targets
└─ .env.example  # Complete environment variable template
```

## Prerequisites

- Python 3.12+ and [`uv`](https://docs.astral.sh/uv/)
- Node.js 22+ and [`pnpm`](https://pnpm.io/)
- Docker & Docker Compose
- Tesseract OCR (for local worker OCR outside Docker)

## Getting Started

```bash
cp .env.example .env
make dev
```

Run `make help` to view all available targets (`dev`, `migrate`, `lint`, `typecheck`, `build`, `gen-types`).

## Build Status

See [docs/PROGRESS.md](docs/PROGRESS.md) for feature-by-feature build progress and [docs/adr/](docs/adr/) for recorded architectural decisions.
