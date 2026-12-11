from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.engine import get_session_factory
from app.models.document import Document
from app.rag.embeddings import Embedder, embed_query_async, get_embedder
from app.rag.vector_store import IndexedChunkHit, PgVectorStore

RRF_K = 60
DEFAULT_CANDIDATE_LIMIT = 20
DEFAULT_TOP_K = 6


@dataclass(frozen=True)
class RetrievedChunk:
    source_label: str
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    page_start: int
    page_end: int
    text: str
    extraction_method: str
    rrf_score: float
    vector_score: float | None
    fts_score: float | None
    vector_rank: int | None
    fts_rank: int | None


@dataclass(frozen=True)
class RetrievalResult:
    sufficient_evidence: bool
    reason: str
    chunks: list[RetrievedChunk]
    diagnostics: dict[str, Any]


async def _filter_ready_owned_documents(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID],
) -> list[uuid.UUID]:
    if not document_ids:
        return []
    result = await session.execute(
        select(Document.id).where(
            Document.user_id == user_id,
            Document.id.in_(document_ids),
            Document.status == "ready",
            Document.deleted_at.is_(None),
        )
    )
    return [row[0] for row in result.all()]


def merge_rrf(
    *,
    vector_hits: list[IndexedChunkHit],
    fts_hits: list[IndexedChunkHit],
    min_similarity: float,
    rrf_k: int = RRF_K,
    top_k: int = DEFAULT_TOP_K,
) -> tuple[list[RetrievedChunk], dict[str, Any]]:
    """Merge vector and FTS rankings using Reciprocal Rank Fusion (k=60)."""
    top_similarity = max((hit.score for hit in vector_hits), default=0.0)
    filtered_vector = [hit for hit in vector_hits if hit.score >= min_similarity]

    merged: dict[uuid.UUID, dict[str, Any]] = {}

    for rank, hit in enumerate(filtered_vector, start=1):
        entry = merged.setdefault(
            hit.chunk_id,
            {
                "hit": hit,
                "rrf": 0.0,
                "vector_score": None,
                "fts_score": None,
                "vector_rank": None,
                "fts_rank": None,
            },
        )
        entry["rrf"] += 1.0 / (rrf_k + rank)
        entry["vector_score"] = hit.score
        entry["vector_rank"] = rank

    for rank, hit in enumerate(fts_hits, start=1):
        entry = merged.setdefault(
            hit.chunk_id,
            {
                "hit": hit,
                "rrf": 0.0,
                "vector_score": None,
                "fts_score": None,
                "vector_rank": None,
                "fts_rank": None,
            },
        )
        entry["rrf"] += 1.0 / (rrf_k + rank)
        entry["fts_score"] = hit.score
        entry["fts_rank"] = rank

    ranked = sorted(
        merged.values(),
        key=lambda item: (
            float(item["rrf"]),
            float(item["vector_score"] or 0.0),
            float(item["fts_score"] or 0.0),
        ),
        reverse=True,
    )[:top_k]

    chunks: list[RetrievedChunk] = []
    for idx, item in enumerate(ranked, start=1):
        hit: IndexedChunkHit = item["hit"]
        chunks.append(
            RetrievedChunk(
                source_label=f"S{idx}",
                chunk_id=hit.chunk_id,
                document_id=hit.document_id,
                document_title=hit.document_title,
                chunk_index=hit.chunk_index,
                page_start=hit.page_start,
                page_end=hit.page_end,
                text=hit.text,
                extraction_method=hit.extraction_method,
                rrf_score=round(float(item["rrf"]), 6),
                vector_score=(
                    round(float(item["vector_score"]), 4)
                    if item["vector_score"] is not None
                    else None
                ),
                fts_score=(
                    round(float(item["fts_score"]), 4)
                    if item["fts_score"] is not None
                    else None
                ),
                vector_rank=item["vector_rank"],
                fts_rank=item["fts_rank"],
            )
        )

    diagnostics: dict[str, Any] = {
        "vector_candidates": len(vector_hits),
        "vector_kept": len(filtered_vector),
        "fts_candidates": len(fts_hits),
        "merged_count": len(chunks),
        "min_similarity": min_similarity,
        "top_similarity": round(float(top_similarity), 4),
    }
    return chunks, diagnostics


async def retrieve_evidence(
    *,
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID],
    query: str,
    embedder: Embedder | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    top_k: int = DEFAULT_TOP_K,
) -> RetrievalResult:
    """Run user-scoped hybrid retrieval (vector top-20 + FTS top-20) merged with RRF."""
    cleaned_query = query.strip()
    if not cleaned_query:
        return RetrievalResult(
            sufficient_evidence=False,
            reason="empty_query",
            chunks=[],
            diagnostics={"reason": "empty_query", "merged_count": 0},
        )

    ready_doc_ids = await _filter_ready_owned_documents(
        session,
        user_id=user_id,
        document_ids=document_ids,
    )
    if not ready_doc_ids:
        return RetrievalResult(
            sufficient_evidence=False,
            reason="no_ready_documents",
            chunks=[],
            diagnostics={"reason": "no_ready_documents", "merged_count": 0},
        )

    resolved_embedder = embedder or get_embedder(settings)
    query_embedding = await embed_query_async(resolved_embedder, cleaned_query)
    factory = session_factory or get_session_factory()

    async def _run_vector() -> list[IndexedChunkHit]:
        async with factory() as vec_session:
            store = PgVectorStore(vec_session)
            return await store.search_vector(
                user_id=user_id,
                document_ids=ready_doc_ids,
                query_embedding=query_embedding,
                limit=DEFAULT_CANDIDATE_LIMIT,
            )

    async def _run_fts() -> list[IndexedChunkHit]:
        async with factory() as fts_session:
            store = PgVectorStore(fts_session)
            return await store.search_fulltext(
                user_id=user_id,
                document_ids=ready_doc_ids,
                query=cleaned_query,
                limit=DEFAULT_CANDIDATE_LIMIT,
            )

    vector_hits, fts_hits = await asyncio.gather(_run_vector(), _run_fts())
    chunks, diagnostics = merge_rrf(
        vector_hits=vector_hits,
        fts_hits=fts_hits,
        min_similarity=settings.retrieval_min_similarity,
        rrf_k=RRF_K,
        top_k=top_k,
    )

    if not chunks:
        diagnostics["reason"] = "insufficient_evidence"
        return RetrievalResult(
            sufficient_evidence=False,
            reason="insufficient_evidence",
            chunks=[],
            diagnostics=diagnostics,
        )

    diagnostics["reason"] = "ok"
    return RetrievalResult(
        sufficient_evidence=True,
        reason="ok",
        chunks=chunks,
        diagnostics=diagnostics,
    )
