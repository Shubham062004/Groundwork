# ADR 0003: PostgreSQL 16 + pgvector and Async SQLAlchemy 2.0

## Status
Accepted

## Context
Groundwork stores relational entities (users, sessions, documents, topics, chats, exams, attempts, mastery analytics) alongside 384-dimensional chunk embeddings and full-text search vectors (`tsvector`). Using a separate vector database creates synchronization risks on document deletion and ownership filtering.

## Decision
Use PostgreSQL 16 with the `pgvector` and `citext` extensions from day one, accessed through async SQLAlchemy 2.0 (`asyncpg`), Alembic migrations, and a `VectorStore` abstraction over pgvector.

## Consequences
- Every query filters ownership directly in SQL (`user_id`), avoiding cross-store ACL drift.
- Deleting a document cascades to its chunks and vectors atomically in a single transaction.
- Hybrid search combines pgvector cosine similarity with PostgreSQL `tsvector` full-text search without operating a separate search service.
- All primary keys use time-ordered UUIDv7 and all tables include timezone-aware UTC `created_at`/`updated_at` timestamps.
