SHELL := /bin/sh

COMPOSE_DEV := docker compose -f infra/docker-compose.dev.yml

.PHONY: help dev dev-infra dev-infra-down dev-api dev-worker dev-web migrate lint typecheck build gen-types clean

help: ## Show available targets
	@awk 'BEGIN {FS = ":.*##"; printf "Usage: make <target>\n\nTargets:\n"} /^[a-zA-Z0-9_-]+:.*?##/ { printf "  %-16s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

dev: ## Start local infrastructure, run migrations, and launch API, worker, and web with hot reload
	@if [ ! -f .env ] && [ -f .env.example ]; then cp .env.example .env; echo "Created .env from .env.example"; fi
	@$(MAKE) dev-infra
	@$(MAKE) migrate
	@trap 'kill 0' INT TERM EXIT; \
	$(MAKE) dev-api & \
	$(MAKE) dev-worker & \
	$(MAKE) dev-web & \
	wait

dev-infra: ## Start local Docker services (Postgres+pgvector, Redis, MinIO, Mailpit)
	@if [ -f infra/docker-compose.dev.yml ]; then \
		$(COMPOSE_DEV) up -d --wait; \
	else \
		echo "infra/docker-compose.dev.yml not yet initialized"; \
	fi

dev-infra-down: ## Stop local Docker services
	@if [ -f infra/docker-compose.dev.yml ]; then \
		$(COMPOSE_DEV) down; \
	fi

dev-api: ## Run FastAPI backend with reload
	@if [ -f apps/api/pyproject.toml ]; then \
		uv run --directory apps/api uvicorn app.main:app --reload --host 0.0.0.0 --port 8000; \
	else \
		echo "apps/api not yet initialized"; \
	fi

dev-worker: ## Run arq background worker
	@if [ -f apps/api/pyproject.toml ] && [ -f apps/api/app/workers/settings.py ]; then \
		uv run --directory apps/api arq app.workers.settings.WorkerSettings; \
	else \
		echo "apps/api worker not yet initialized"; \
	fi

dev-web: ## Run Vite React frontend dev server
	@if [ -f apps/web/package.json ]; then \
		pnpm --dir apps/web dev; \
	else \
		echo "apps/web not yet initialized"; \
	fi

migrate: ## Run Alembic database migrations to head
	@if [ -f apps/api/alembic.ini ]; then \
		uv run --directory apps/api alembic upgrade head; \
	else \
		echo "apps/api alembic not yet initialized"; \
	fi

lint: ## Run linters for API and web
	@if [ -f apps/api/pyproject.toml ]; then \
		uv run --directory apps/api ruff check .; \
	fi
	@if [ -f apps/web/package.json ]; then \
		pnpm --dir apps/web lint; \
	fi

typecheck: ## Run static type checking for API and web
	@if [ -f apps/api/pyproject.toml ]; then \
		uv run --directory apps/api mypy app; \
	fi
	@if [ -f apps/web/package.json ]; then \
		pnpm --dir apps/web typecheck; \
	fi

build: ## Build production bundles / verify imports
	@if [ -f apps/api/pyproject.toml ]; then \
		uv run --directory apps/api python -m compileall -q app; \
	fi
	@if [ -f apps/web/package.json ]; then \
		pnpm --dir apps/web build; \
	fi

gen-types: ## Generate TypeScript OpenAPI types from FastAPI schema
	@if [ -f apps/api/pyproject.toml ] && [ -f apps/web/package.json ]; then \
		DATABASE_URL="$${DATABASE_URL:-postgresql+asyncpg://groundwork:groundwork@localhost:5432/groundwork}" \
		REDIS_URL="$${REDIS_URL:-redis://localhost:6379/0}" \
		SESSION_SECRET="$${SESSION_SECRET:-dev-session-secret-change-me-in-production-32bytes}" \
		uv run --directory apps/api python -c "import json; from app.main import create_app; print(json.dumps(create_app().openapi()))" > apps/web/openapi.json; \
		pnpm --dir apps/web gen:types; \
		rm -f apps/web/openapi.json; \
	else \
		echo "API and web must both be initialized before generating types"; \
	fi

clean: ## Remove local build and cache artifacts
	@rm -rf apps/web/dist apps/web/.vite apps/api/.mypy_cache apps/api/.ruff_cache
