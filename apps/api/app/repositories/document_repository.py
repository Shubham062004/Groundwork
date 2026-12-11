from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import Chunk
from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.models.topic import Topic
from app.repositories.base import BaseRepository, decode_cursor, encode_cursor


class DocumentRepository(BaseRepository[Document]):
    """Data access layer for Documents, strictly scoped by user_id."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_by_id_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Document | None:
        stmt = select(Document).where(Document.id == document_id, Document.user_id == user_id)
        if not include_deleted:
            stmt = stmt.where(Document.deleted_at.is_(None))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_active_by_sha256(self, *, user_id: uuid.UUID, sha256: str) -> Document | None:
        result = await self.session.execute(
            select(Document).where(
                Document.user_id == user_id,
                Document.sha256 == sha256,
                Document.deleted_at.is_(None),
            )
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        *,
        user_id: uuid.UUID,
        cursor: str | None = None,
        limit: int = 20,
        status: str | None = None,
    ) -> tuple[list[Document], str | None, bool]:
        stmt = select(Document).where(
            Document.user_id == user_id,
            Document.deleted_at.is_(None),
        )
        if status:
            stmt = stmt.where(Document.status == status)
        if cursor:
            cursor_ts, cursor_id = decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    Document.created_at < cursor_ts,
                    and_(Document.created_at == cursor_ts, Document.id < cursor_id),
                )
            )

        stmt = stmt.order_by(Document.created_at.desc(), Document.id.desc()).limit(limit + 1)
        result = await self.session.execute(stmt)
        rows = list(result.scalars().all())
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = (
            encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None
        )
        return items, next_cursor, has_more

    async def get_latest_ingest_jobs_map(
        self,
        *,
        document_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, ProcessingJob]:
        if not document_ids:
            return {}
        stmt = (
            select(ProcessingJob)
            .where(
                ProcessingJob.document_id.in_(document_ids),
                ProcessingJob.kind == "ingest",
            )
            .order_by(ProcessingJob.document_id, ProcessingJob.created_at.desc())
        )
        result = await self.session.execute(stmt)
        mapping: dict[uuid.UUID, ProcessingJob] = {}
        for job in result.scalars().all():
            if job.document_id not in mapping:
                mapping[job.document_id] = job
        return mapping

    async def get_counts_for_document(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> tuple[int, int]:
        chunk_res = await self.session.execute(
            select(func.count(Chunk.id)).where(
                Chunk.document_id == document_id,
                Chunk.user_id == user_id,
            )
        )
        topic_res = await self.session.execute(
            select(func.count(Topic.id)).where(
                Topic.document_id == document_id,
                Topic.user_id == user_id,
            )
        )
        return int(chunk_res.scalar_one() or 0), int(topic_res.scalar_one() or 0)

    async def create(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str,
        original_filename: str,
        storage_key: str,
        sha256: str,
        size_bytes: int,
        page_count: int,
        status: str = "uploaded",
    ) -> Document:
        document = Document(
            id=document_id,
            user_id=user_id,
            title=title,
            original_filename=original_filename,
            storage_key=storage_key,
            sha256=sha256,
            size_bytes=size_bytes,
            page_count=page_count,
            status=status,
        )
        self.session.add(document)
        await self.session.flush()
        return document

    async def rename(self, document: Document, *, title: str) -> Document:
        document.title = title.strip()[:255]
        await self.session.flush()
        return document

    async def mark_deleted(self, document: Document, deleted_at: datetime) -> None:
        document.deleted_at = deleted_at
        await self.session.flush()
