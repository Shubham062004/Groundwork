# ADR 0012: Single-Origin Deployment with Caddy, Docker Compose, and S3 Backups

## Status
Accepted

## Context
Serving the SPA and API from separate origins complicates session cookies (`SameSite=Lax`, CSRF headers) and CORS configuration, while VPS deployments require automated TLS, zero public exposure of stateful databases, and reliable off-host backups.

## Decision
Deploy all runtime containers behind **Caddy** via `infra/docker-compose.prod.yml`:
- Caddy terminates TLS automatically, serves the built React static bundle from `/srv`, reverse-proxies `/api/*` to `api:8000` with unbuffered SSE flushing (`flush_interval -1`), and injects HSTS, CSP, `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy` headers.
- PostgreSQL 16 (with `pgvector`) and Redis listen only on the private Docker network with no host port mappings.
- Alembic migrations execute in a dedicated one-off `migrate` service before `api` and `worker` start.
- Uploaded PDFs reside in S3-compatible object storage (`STORAGE_BACKEND=s3`), while `infra/backup.sh` performs compressed `pg_dump` backups uploaded to object storage with 14-day retention.

## Consequences
- Browsers interact with one origin (`https://$SITE_ADDRESS`), keeping `gw_session` HttpOnly cookies and `gw_csrf` headers reliable and simple.
- Database/Redis attack surface is eliminated from the public internet, and VPS disk loss does not forfeit uploaded PDFs or database state.
