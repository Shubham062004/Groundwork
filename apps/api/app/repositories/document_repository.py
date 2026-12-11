from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.repositories.base import BaseRepository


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

    async def mark_deleted(self, document: Document, deleted_at: datetime) -> None:
        document.deleted_at = deleted_at
        await self.session.flush()
