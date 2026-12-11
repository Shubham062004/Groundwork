# ADR 0001: Monorepo Structure and Tooling

## Status
Accepted

## Context
Groundwork consists of a Python FastAPI backend (`apps/api`), an async background worker sharing backend domain logic and RAG pipelines, a React + TypeScript SPA (`apps/web`), Docker infrastructure (`infra/`), and architectural/operational documentation (`docs/`).

## Decision
Use a single monorepo layout:
- `apps/api` managed with `uv` (Python 3.12+, `ruff`, `mypy`)
- `apps/web` managed with `pnpm` (React 18, TypeScript, Vite, ESLint, `tsc --noEmit`)
- `infra/` for development and production Docker Compose, Caddy, and backup scripts
- `docs/` for architecture documentation, ADRs, API reference, deployment guide, and progress tracking
- A root `Makefile` providing unified commands (`dev`, `migrate`, `lint`, `typecheck`, `build`, `gen-types`)

## Consequences
- Cross-layer features (API schema + OpenAPI TypeScript generation + React UI) can be built and committed atomically.
- Shared tooling conventions (`.editorconfig`, `.gitignore`, `.env.example`) enforce consistency across Python and TypeScript without external monorepo orchestration overhead.
