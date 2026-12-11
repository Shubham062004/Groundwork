# ADR 0008: Local BGE Embeddings and VectorStore Interface

## Status
Accepted

## Context
Groundwork requires semantic retrieval over student PDFs without sending raw document corpora to third-party embedding APIs or coupling business logic to a single vector engine.

## Decision
Use local `BAAI/bge-small-en-v1.5` (384-dim normalized embeddings) via `sentence-transformers` behind an `Embedder` protocol (`app/rag/embeddings.py`), and persist vectors + generated English `tsvector` full-text indexes inside PostgreSQL `chunks` behind a `VectorStore` protocol (`app/rag/vector_store.py`). Store `embedding_model` on every chunk row.

## Consequences
- Embeddings run privately with zero per-token embedding API cost and are pre-baked into Docker images.
- Every chunk preserves `embedding_model`, enabling targeted re-indexing when upgrading models.
- Swapping `PgVectorStore` for Qdrant or Chroma later requires implementing only `VectorStore`.
