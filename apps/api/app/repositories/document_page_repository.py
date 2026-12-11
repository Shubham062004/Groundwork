from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_page import DocumentPage
from app.rag.normalize import NormalizedPage
from app.repositories.base import BaseRepository


class DocumentPageRepository(BaseRepository[DocumentPage]):
    """Data access layer for extracted PDF pages."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def replace_for_document(
        self,
        document_id: uuid.UUID,
        pages: list[NormalizedPage],
    ) -> None:
        await self.session.execute(
            delete(DocumentPage).where(DocumentPage.document_id == document_id)
        )
        rows = [
            DocumentPage(
                document_id=document_id,
                page_number=page.page_number,
                text=page.text,
                extraction_method=page.extraction_method,
                ocr_confidence=page.ocr_confidence,
                char_count=page.char_count,
            )
            for page in pages
        ]
        self.session.add_all(rows)
        await self.session.flush()

    async def get_page_for_user(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        page_number: int,
    ) -> DocumentPage | None:
        result = await self.session.execute(
            select(DocumentPage)
            .join(Document, DocumentPage.document_id == Document.id)
            .where(
                DocumentPage.document_id == document_id,
                DocumentPage.page_number == page_number,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
        )
        return result.scalar_one_or_none()

    async def list_for_document_user(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[DocumentPage]:
        result = await self.session.execute(
            select(DocumentPage)
            .join(Document, DocumentPage.document_id == Document.id)
            .where(
                DocumentPage.document_id == document_id,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
            .order_by(DocumentPage.page_number.asc())
        )
        return list(result.scalars().all())
