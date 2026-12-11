# Groundwork Deployment Guide

This guide covers deploying Groundwork cleanly on a Linux VPS with Docker Compose, Caddy (automatic TLS + security headers), PostgreSQL 16 + `pgvector`, Redis 7, and S3-compatible object storage (Cloudflare R2, AWS S3, or MinIO).

---

## 1. Minimum VPS Requirements

- **Compute:** **2 vCPU / 4 GB RAM minimum** (4 GB+ recommended when OCRing 300 DPI scanned PDFs concurrently with local `BAAI/bge-small-en-v1.5` embedding inference).
- **Storage:** 20 GB+ SSD for container images, PostgreSQL data, Redis AOF, and temporary PDF staging.
- **Software:** Docker Engine 24+, Docker Compose v2, `git`, and a standard Linux distro (Ubuntu 24.04 LTS / Debian 12).
- **Firewall:** Open only TCP `22` (SSH), TCP `80`, TCP `443`, and UDP `443` (HTTP/3). PostgreSQL (`5432`) and Redis (`6379`) remain bound strictly to the private Docker bridge network.

---

## 2. DNS & Object Storage Preparation

1. Create an S3-compatible bucket (e.g., `groundwork-prod` in Cloudflare R2 or AWS S3) with private access only and an API key/secret scoped to that bucket.
2. Point DNS `A` (and optional `AAAA`) records for your domain (e.g. `groundwork.example.com`) to the VPS public IP.

---

## 3. Production Environment Configuration

Clone the repository onto the VPS and create `.env` from `.env.example`:

```bash
git clone <your-repo-url> groundwork
cd groundwork
cp .env.example .env
```

Set the required production values in `.env`:

```env
APP_ENV=production
SITE_ADDRESS=groundwork.example.com
WEB_URL=https://groundwork.example.com
CORS_ALLOWED_ORIGINS=https://groundwork.example.com
COOKIE_SECURE=true

# Generate strong secrets, e.g. `openssl rand -hex 32`
SESSION_SECRET=<random-64-char-hex-secret>
POSTGRES_USER=groundwork
POSTGRES_PASSWORD=<strong-database-password>
POSTGRES_DB=groundwork

# Object storage (S3 / Cloudflare R2)
STORAGE_BACKEND=s3
S3_ENDPOINT_URL=https://<account-id>.r2.cloudflarestorage.com   # leave empty for standard AWS S3
S3_ACCESS_KEY_ID=<access-key>
S3_SECRET_ACCESS_KEY=<secret-key>
S3_BUCKET_NAME=groundwork-prod
S3_REGION=auto                                                  # or your AWS region (e.g. us-east-1)

# LLM provider & model tiers
LLM_PROVIDER=anthropic
LLM_MODEL_QUALITY=claude-sonnet-5-5
LLM_MODEL_FAST=claude-haiku-5-5
ANTHROPIC_API_KEY=<sk-ant-...>
USER_MONTHLY_TOKEN_LIMIT=1000000

# Transactional email for password resets (smtp or resend)
EMAIL_BACKEND=resend
EMAIL_FROM=Groundwork <no-reply@groundwork.example.com>
RESEND_API_KEY=<re_...>

# Backups
BACKUP_S3_PREFIX=backups/postgres
BACKUP_RETENTION_DAYS=14
```

> **Note:** Inside `infra/docker-compose.prod.yml`, `DATABASE_URL` (`postgresql+asyncpg://...postgres:5432/...`) and `REDIS_URL` (`redis://redis:6379/0`) automatically resolve to the internal container hostnames.

---

## 4. First Deployment

Build images and start all services. `migrate` automatically runs `alembic upgrade head` once PostgreSQL passes its healthcheck before `api` and `worker` launch:

```bash
docker compose -f infra/docker-compose.prod.yml --env-file .env up -d --build
```

Verify health once containers finish starting:

```bash
docker compose -f infra/docker-compose.prod.yml ps
curl -fsS https://groundwork.example.com/api/v1/health
```

Expected health status: `"status": "ok"` (after the worker posts its first heartbeat within a few seconds of boot) and `db`, `redis`, `storage`, and `worker` all reporting `"ok"`.

---

## 5. Upgrading a Running Deployment

1. Pull the target release commit or tag and take a pre-upgrade backup:
   ```bash
   ./infra/backup.sh
   git fetch --tags
   git checkout v0.1.0   # or target release/branch
   ```
2. Rebuild images and apply database migrations:
   ```bash
   docker compose -f infra/docker-compose.prod.yml --env-file .env build
   docker compose -f infra/docker-compose.prod.yml --env-file .env run --rm migrate
   docker compose -f infra/docker-compose.prod.yml --env-file .env up -d --remove-orphans
   ```
3. Confirm migrations and service health:
   ```bash
   curl -fsS https://groundwork.example.com/api/v1/health
   ```

---

## 6. Nightly Backups (`infra/backup.sh`)

`infra/backup.sh` dumps PostgreSQL cleanly (`--no-owner --no-acl --clean --if-exists`), compresses with `gzip -9`, uploads to `s3://${S3_BUCKET_NAME}/${BACKUP_S3_PREFIX}/groundwork_<UTC_TIMESTAMP>.sql.gz`, and deletes backup objects older than `BACKUP_RETENTION_DAYS` (default `14`).

Schedule it nightly at 03:00 UTC via root or deploy user `crontab -e`:

```cron
0 3 * * * cd /opt/groundwork && ./infra/backup.sh >> /var/log/groundwork-backup.log 2>&1
```

Test a manual backup immediately after deploy:

```bash
chmod +x infra/backup.sh
./infra/backup.sh
```

---

## 7. Restore Procedure

Follow these exact steps to restore PostgreSQL from an off-host backup archive (for example during disaster recovery or before rolling back a bad migration):

1. **Locate and download the desired archive from object storage** (replace `<KEY>` with the backup object key from your S3/R2 bucket):
   ```bash
   cd /opt/groundwork
   docker compose -f infra/docker-compose.prod.yml --env-file .env exec -T api \
     python -c '
   import os, sys, boto3
   c = boto3.client(
       "s3",
       endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None,
       region_name=os.environ.get("S3_REGION", "us-east-1"),
       aws_access_key_id=os.environ.get("S3_ACCESS_KEY_ID"),
       aws_secret_access_key=os.environ.get("S3_SECRET_ACCESS_KEY"),
   )
   for p in c.get_paginator("list_objects_v2").paginate(
       Bucket=os.environ["S3_BUCKET_NAME"],
       Prefix=os.environ.get("BACKUP_S3_PREFIX", "backups/postgres"),
   ):
       for o in p.get("Contents", []):
           print(o["LastModified"].isoformat(), o["Size"], o["Key"])
   '
   ```
   Download the selected key to `/tmp/restore.sql.gz`:
   ```bash
   docker compose -f infra/docker-compose.prod.yml --env-file .env exec -T api \
     python -c '
   import os, sys, boto3
   c = boto3.client(
       "s3",
       endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None,
       region_name=os.environ.get("S3_REGION", "us-east-1"),
       aws_access_key_id=os.environ.get("S3_ACCESS_KEY_ID"),
       aws_secret_access_key=os.environ.get("S3_SECRET_ACCESS_KEY"),
   )
   sys.stdout.buffer.write(c.get_object(Bucket=os.environ["S3_BUCKET_NAME"], Key=sys.argv[1])["Body"].read())
   ' "backups/postgres/groundwork_YYYYMMDDTHHMMSSZ.sql.gz" > /tmp/restore.sql.gz
   ```

2. **Stop write traffic** by stopping `api` and `worker` while leaving `postgres` healthy:
   ```bash
   docker compose -f infra/docker-compose.prod.yml --env-file .env stop api worker
   ```

3. **Restore the dump into PostgreSQL** (load `.env` first so `$POSTGRES_USER` and `$POSTGRES_DB` resolve):
   ```bash
   set -a && source .env && set +a
   gunzip -c /tmp/restore.sql.gz | \
     docker compose -f infra/docker-compose.prod.yml --env-file .env exec -T postgres \
     psql -v ON_ERROR_STOP=1 -U "${POSTGRES_USER:-groundwork}" -d "${POSTGRES_DB:-groundwork}"
   ```

4. **Ensure schema alignment & bring services back up**:
   ```bash
   docker compose -f infra/docker-compose.prod.yml --env-file .env run --rm migrate
   docker compose -f infra/docker-compose.prod.yml --env-file .env start api worker
   rm -f /tmp/restore.sql.gz
   ```

5. **Verify recovery**:
   ```bash
   curl -fsS https://groundwork.example.com/api/v1/health
   ```
