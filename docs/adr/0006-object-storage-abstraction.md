# ADR 0006: Object Storage Abstraction (Local & S3-Compatible)

## Status
Accepted

## Context
Uploaded PDFs must persist across container restarts and deployments in production, while local development should run cleanly without requiring remote object storage credentials.

## Decision
Define a `Storage` Protocol (`app/storage/base.py`) supporting file upload, byte upload, async chunk streaming, local download for worker processing, prefix deletion, and health checks. Provide a path-traversal-safe `LocalStorage` backend for local development and an `S3Storage` (`boto3`) backend compatible with MinIO, Cloudflare R2, and AWS S3.

## Consequences
- Document services and background workers remain storage-agnostic.
- Originals are streamed to/from disk without buffering entire multi-megabyte PDFs in memory.
- Switching between local disk, MinIO, and production R2/S3 is a pure environment configuration change (`STORAGE_BACKEND`).
