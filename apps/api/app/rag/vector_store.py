from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import Chunk
from app.models.document import Document
from app.rag.chunking import TextChunk


@dataclass(frozen=True)
class IndexedChunkHit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    page_start: int
    page_end: int
    text: str
    token_count: int
    topic_id: uuid.UUID | None
    extraction_method: str
    score: float


class VectorStore(Protocol):
    """Abstract vector and full-text chunk index scoped strictly by user_id."""

    async def replace_document_chunks(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
        embedding_model: str,
        topic_ids: list[uuid.UUID | None] | None = None,
    ) -> list[Chunk]:
        """Idempotently replace all stored chunks for a document inside the caller's transaction."""
        ...

    async def search_vector(
        self,
        *,
        user_id: uuid.UUID,
        document_ids: list[uuid.UUID],
        query_embedding: list[float],
        limit: int = 20,
    ) -> list[IndexedChunkHit]:
        """Return top cosine-similarity chunks owned by user_id across ready documents."""
        ...

    async def search_fulltext(
        self,
        *,
        user_id: uuid.UUID,
        document_ids: list[uuid.UUID],
        query: str,
        limit: int = 20,
    ) -> list[IndexedChunkHit]:
        """Return top full-text matches owned by user_id across ready documents."""
        ...


class PgVectorStore:
    """PostgreSQL pgvector + tsvector implementation of VectorStore."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def replace_document_chunks(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
        embedding_model: str,
        topic_ids: list[uuid.UUID | None] | None = None,
    ) -> list[Chunk]:
        await self.session.execute(
            delete(Chunk).where(Chunk.document_id == document_id, Chunk.user_id == user_id)
        )
        resolved_topics = topic_ids if topic_ids is not None else [None] * len(chunks)
        rows: list[Chunk] = []
        for chunk, vector, topic_id in zip(chunks, embeddings, resolved_topics, strict=True):
            rows.append(
                Chunk(
                    document_id=document_id,
                    user_id=user_id,
                    chunk_index=chunk.chunk_index,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    text=chunk.text,
                    token_count=chunk.token_count,
                    topic_id=topic_id,
                    extraction_method=chunk.extraction_method,
                    embedding=vector,
                    embedding_model=embedding_model,
                    content_hash=chunk.content_hash,
                )
            )
        self.session.add_all(rows)
        await self.session.flush()
        return rows

    async def search_vector(
        self,
        *,
        user_id: uuid.UUID,
        document_ids: list[uuid.UUID],
        query_embedding: list[float],
        limit: int = 20,
    ) -> list[IndexedChunkHit]:
        if not document_ids:
            return []
        similarity = (1.0 - Chunk.embedding.cosine_distance(query_embedding)).label("similarity")
        stmt = (
            select(Chunk, Document.title, similarity)
            .join(Document, Chunk.document_id == Document.id)
            .where(
                Chunk.user_id == user_id,
                Chunk.document_id.in_(document_ids),
                Document.user_id == user_id,
                Document.status == "ready",
                Document.deleted_at.is_(None),
            )
            .order_by(Chunk.embedding.cosine_distance(query_embedding).asc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        hits: list[IndexedChunkHit] = []
        for chunk, doc_title, sim in result.all():
            hits.append(
                IndexedChunkHit(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    document_title=str(doc_title),
                    chunk_index=chunk.chunk_index,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    text=chunk.text,
                    token_count=chunk.token_count,
                    topic_id=chunk.topic_id,
                    extraction_method=chunk.extraction_method,
                    score=float(sim),
                )
            )
        return hits

    async def search_fulltext(
        self,
        *,
        user_id: uuid.UUID,
        document_ids: list[uuid.UUID],
        query: str,
        limit: int = 20,
    ) -> list[IndexedChunkHit]:
        cleaned = query.strip()
        if not document_ids or not cleaned:
            return []
        ts_query = func.websearch_to_tsquery("english", cleaned)
        rank = func.ts_rank_cd(Chunk.tsv, ts_query).label("rank")
        stmt = (
            select(Chunk, Document.title, rank)
            .join(Document, Chunk.document_id == Document.id)
            .where(
                Chunk.user_id == user_id,
                Chunk.document_id.in_(document_ids),
                Document.user_id == user_id,
                Document.status == "ready",
                Document.deleted_at.is_(None),
                Chunk.tsv.op("@@")(ts_query),
            )
            .order_by(rank.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        hits: list[IndexedChunkHit] = []
        for chunk, doc_title, score in result.all():
            hits.append(
                IndexedChunkHit(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    document_title=str(doc_title),
                    chunk_index=chunk.chunk_index,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    text=chunk.text,
                    token_count=chunk.token_count,
                    topic_id=chunk.topic_id,
                    extraction_method=chunk.extraction_method,
                    score=float(score),
                )
            )
        return hits
