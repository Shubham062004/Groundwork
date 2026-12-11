from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.repositories.document_repository import DocumentRepository
from app.repositories.topic_repository import TopicRepository
from app.schemas.topic import TopicResponse


class TopicService:
    """Service managing document topic outlines (list, rename, merge, delete)."""

    def __init__(self, session: AsyncSession) -> None:
        self.db = session
        self.documents = DocumentRepository(session)
        self.topics = TopicRepository(session)

    async def list_document_topics(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[TopicResponse]:
        document = await self.documents.get_by_id_for_user(document_id, user_id)
        if document is None:
            raise NotFoundError(
                code="DOCUMENT_NOT_FOUND",
                message="Document not found",
            )
        items = await self.topics.list_for_document_user(
            document_id=document_id,
            user_id=user_id,
        )
        responses: list[TopicResponse] = []
        for entry in items:
            model = TopicResponse.model_validate(entry.topic)
            model.chunk_count = entry.chunk_count
            responses.append(model)
        return responses

    async def rename_topic(
        self,
        *,
        topic_id: uuid.UUID,
        user_id: uuid.UUID,
        name: str,
    ) -> TopicResponse:
        topic = await self.topics.get_by_id_for_user(topic_id=topic_id, user_id=user_id)
        if topic is None:
            raise NotFoundError(code="TOPIC_NOT_FOUND", message="Topic not found")

        cleaned = " ".join(name.strip().split())
        if not cleaned:
            raise BadRequestError(code="INVALID_TOPIC_NAME", message="Topic name cannot be blank")

        new_slug = self.topics.build_slug(cleaned)
        if await self.topics.slug_exists_in_document(
            document_id=topic.document_id,
            slug=new_slug,
            exclude_topic_id=topic.id,
        ):
            raise ConflictError(
                code="TOPIC_ALREADY_EXISTS",
                message="Another topic in this document already uses that name",
            )

        updated = await self.topics.rename(topic, new_name=cleaned, new_slug=new_slug)
        chunk_count = await self.topics.count_chunks_for_topic(topic_id=updated.id, user_id=user_id)
        await self.db.commit()
        await self.db.refresh(updated)
        response = TopicResponse.model_validate(updated)
        response.chunk_count = chunk_count
        return response

    async def merge_topics(
        self,
        *,
        user_id: uuid.UUID,
        target_topic_id: uuid.UUID,
        source_topic_ids: list[uuid.UUID],
    ) -> TopicResponse:
        unique_sources = [tid for tid in dict.fromkeys(source_topic_ids) if tid != target_topic_id]
        if not unique_sources:
            raise BadRequestError(
                code="INVALID_TOPIC_MERGE",
                message="Provide at least one distinct source topic to merge",
            )

        target = await self.topics.get_by_id_for_user(topic_id=target_topic_id, user_id=user_id)
        if target is None:
            raise NotFoundError(code="TOPIC_NOT_FOUND", message="Target topic not found")

        sources = await self.topics.get_many_for_user(topic_ids=unique_sources, user_id=user_id)
        if len(sources) != len(unique_sources):
            raise NotFoundError(
                code="TOPIC_NOT_FOUND",
                message="One or more source topics were not found",
            )

        if any(src.document_id != target.document_id for src in sources):
            raise BadRequestError(
                code="TOPIC_MERGE_DOCUMENT_MISMATCH",
                message="Topics can only be merged within the same document",
            )

        await self.topics.reassign_and_delete(
            user_id=user_id,
            target=target,
            source_ids=unique_sources,
        )
        chunk_count = await self.topics.count_chunks_for_topic(topic_id=target.id, user_id=user_id)
        await self.db.commit()
        await self.db.refresh(target)
        response = TopicResponse.model_validate(target)
        response.chunk_count = chunk_count
        return response

    async def delete_topic(
        self,
        *,
        topic_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        topic = await self.topics.get_by_id_for_user(topic_id=topic_id, user_id=user_id)
        if topic is None:
            raise NotFoundError(code="TOPIC_NOT_FOUND", message="Topic not found")
        await self.topics.delete_topic(topic)
        await self.db.commit()
