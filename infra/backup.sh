#!/usr/bin/env bash
set -euo pipefail

# Nightly PostgreSQL backup script: dumps Groundwork DB, compresses with gzip,
# uploads to S3-compatible object storage, and prunes backups older than retention days.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-${SCRIPT_DIR}/docker-compose.prod.yml}"

COMPOSE_ARGS=(-f "${COMPOSE_FILE}")
if [[ -f "${ROOT_DIR}/.env" ]]; then
  COMPOSE_ARGS+=(--env-file "${ROOT_DIR}/.env")
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

POSTGRES_USER="${POSTGRES_USER:-groundwork}"
POSTGRES_DB="${POSTGRES_DB:-groundwork}"
S3_BUCKET_NAME="${S3_BUCKET_NAME:?S3_BUCKET_NAME must be set}"
BACKUP_S3_PREFIX="${BACKUP_S3_PREFIX:-backups/postgres}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TMP_DIR="$(mktemp -d)"
ARCHIVE_NAME="groundwork_${TIMESTAMP}.sql.gz"
ARCHIVE_PATH="${TMP_DIR}/${ARCHIVE_NAME}"
OBJECT_KEY="${BACKUP_S3_PREFIX%/}/${ARCHIVE_NAME}"

cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

echo "[backup] Dumping PostgreSQL database '${POSTGRES_DB}'..."
docker compose "${COMPOSE_ARGS[@]}" exec -T postgres \
  pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --no-owner --no-acl --clean --if-exists \
  | gzip -9 > "${ARCHIVE_PATH}"

if [[ ! -s "${ARCHIVE_PATH}" ]]; then
  echo "[backup] Error: generated backup archive is empty" >&2
  exit 1
fi

echo "[backup] Uploading '${OBJECT_KEY}' to bucket '${S3_BUCKET_NAME}' and pruning >${BACKUP_RETENTION_DAYS}d..."
docker compose "${COMPOSE_ARGS[@]}" exec -T api \
  python -c '
import os
import sys
from datetime import UTC, datetime, timedelta

import boto3

object_key = sys.argv[1]
prefix = sys.argv[2]
retention_days = int(sys.argv[3])

bucket = os.environ["S3_BUCKET_NAME"]
endpoint_url = os.environ.get("S3_ENDPOINT_URL") or None
region = os.environ.get("S3_REGION", "us-east-1")

client = boto3.client(
    "s3",
    endpoint_url=endpoint_url,
    region_name=region,
    aws_access_key_id=os.environ.get("S3_ACCESS_KEY_ID") or None,
    aws_secret_access_key=os.environ.get("S3_SECRET_ACCESS_KEY") or None,
)

payload = sys.stdin.buffer.read()
client.put_object(
    Bucket=bucket,
    Key=object_key,
    Body=payload,
    ContentType="application/gzip",
)
print(f"[backup] Uploaded s3://{bucket}/{object_key} ({len(payload)} bytes)")

cutoff = datetime.now(UTC) - timedelta(days=retention_days)
paginator = client.get_paginator("list_objects_v2")
deleted = 0
for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
    for obj in page.get("Contents", []):
        key = obj["Key"]
        last_mod = obj["LastModified"]
        if key.endswith(".sql.gz") and last_mod < cutoff:
            client.delete_object(Bucket=bucket, Key=key)
            deleted += 1
print(f"[backup] Retention cleanup complete (deleted={deleted})")
' "${OBJECT_KEY}" "${BACKUP_S3_PREFIX%/}/" "${BACKUP_RETENTION_DAYS}" < "${ARCHIVE_PATH}"
