from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import Chunk
from app.models.document import Document
from app.models.topic import Topic
from app.rag.topics import ExtractedTopic, slugify_topic_name
from app.repositories.base import BaseRepository


@dataclass(frozen=True)
class TopicWithCount:
    topic: Topic
    chunk_count: int


class TopicRepository(BaseRepository[Topic]):
    """Data access layer for document topics, strictly scoped by user_id."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def replace_auto_topics_for_document(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        topics: list[ExtractedTopic],
    ) -> list[Topic]:
        await self.session.execute(
            delete(Topic).where(Topic.document_id == document_id, Topic.user_id == user_id)
        )
        rows = [
            Topic(
                id=item.id,
                user_id=user_id,
                document_id=document_id,
                name=item.name,
                slug=item.slug,
                order_index=item.order_index,
                source="auto",
            )
            for item in topics
        ]
        self.session.add_all(rows)
        await self.session.flush()
        return rows

    async def list_for_document_user(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[TopicWithCount]:
        chunk_counts = (
            select(Chunk.topic_id, func.count(Chunk.id).label("chunk_count"))
            .where(Chunk.document_id == document_id, Chunk.user_id == user_id)
            .group_by(Chunk.topic_id)
            .subquery()
        )
        stmt = (
            select(Topic, func.coalesce(chunk_counts.c.chunk_count, 0))
            .join(Document, Topic.document_id == Document.id)
            .outerjoin(chunk_counts, Topic.id == chunk_counts.c.topic_id)
            .where(
                Topic.document_id == document_id,
                Topic.user_id == user_id,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
            .order_by(Topic.order_index.asc(), Topic.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return [TopicWithCount(topic=topic, chunk_count=int(count)) for topic, count in result.all()]

    async def get_by_id_for_user(
        self,
        *,
        topic_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Topic | None:
        result = await self.session.execute(
            select(Topic)
            .join(Document, Topic.document_id == Document.id)
            .where(
                Topic.id == topic_id,
                Topic.user_id == user_id,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
        )
        return result.scalar_one_or_none()

    async def get_many_for_user(
        self,
        *,
        topic_ids: list[uuid.UUID],
        user_id: uuid.UUID,
    ) -> list[Topic]:
        if not topic_ids:
            return []
        result = await self.session.execute(
            select(Topic)
            .join(Document, Topic.document_id == Document.id)
            .where(
                Topic.id.in_(topic_ids),
                Topic.user_id == user_id,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
        )
        return list(result.scalars().all())

    async def count_chunks_for_topic(self, *, topic_id: uuid.UUID, user_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count(Chunk.id)).where(
                Chunk.topic_id == topic_id,
                Chunk.user_id == user_id,
            )
        )
        return int(result.scalar_one() or 0)

    async def slug_exists_in_document(
        self,
        *,
        document_id: uuid.UUID,
        slug: str,
        exclude_topic_id: uuid.UUID,
    ) -> bool:
        result = await self.session.execute(
            select(Topic.id).where(
                Topic.document_id == document_id,
                Topic.slug == slug,
                Topic.id != exclude_topic_id,
            )
        )
        return result.scalar_one_or_none() is not None

    async def rename(self, topic: Topic, *, new_name: str, new_slug: str) -> Topic:
        topic.name = new_name.strip()
        topic.slug = new_slug
        topic.source = "user"
        await self.session.flush()
        return topic

    async def reassign_and_delete(
        self,
        *,
        user_id: uuid.UUID,
        target: Topic,
        source_ids: list[uuid.UUID],
    ) -> None:
        if not source_ids:
            return
        await self.session.execute(
            update(Chunk)
            .where(Chunk.user_id == user_id, Chunk.topic_id.in_(source_ids))
            .values(topic_id=target.id)
        )
        await self.session.execute(
            update(Topic)
            .where(Topic.user_id == user_id, Topic.parent_id.in_(source_ids))
            .values(parent_id=target.id)
        )
        await self.session.execute(
            delete(Topic).where(Topic.user_id == user_id, Topic.id.in_(source_ids))
        )
        target.source = "user"
        await self.session.flush()

    async def delete_topic(self, topic: Topic) -> None:
        await self.session.delete(topic)
        await self.session.flush()

    @staticmethod
    def build_slug(name: str) -> str:
        return slugify_topic_name(name)
