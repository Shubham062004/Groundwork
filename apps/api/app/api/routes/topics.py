from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, get_db, require_csrf
from app.models.user import User
from app.schemas.topic import TopicMergeRequest, TopicRenameRequest, TopicResponse
from app.services.topic_service import TopicService

router = APIRouter(tags=["topics"])


@router.get("/documents/{document_id}/topics", response_model=list[TopicResponse])
async def list_document_topics(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TopicResponse]:
    """List topics extracted or edited for a document owned by the current user."""
    service = TopicService(db)
    return await service.list_document_topics(document_id=document_id, user_id=user.id)


@router.patch(
    "/topics/{topic_id}",
    response_model=TopicResponse,
    dependencies=[Depends(require_csrf)],
)
async def rename_topic(
    topic_id: uuid.UUID,
    payload: TopicRenameRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TopicResponse:
    """Rename a topic owned by the current user."""
    service = TopicService(db)
    return await service.rename_topic(topic_id=topic_id, user_id=user.id, name=payload.name)


@router.post(
    "/topics/merge",
    response_model=TopicResponse,
    dependencies=[Depends(require_csrf)],
)
async def merge_topics(
    payload: TopicMergeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TopicResponse:
    """Merge one or more source topics into a target topic within the same document."""
    service = TopicService(db)
    return await service.merge_topics(
        user_id=user.id,
        target_topic_id=payload.target_topic_id,
        source_topic_ids=payload.source_topic_ids,
    )


@router.delete(
    "/topics/{topic_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_topic(
    topic_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a topic owned by the current user."""
    service = TopicService(db)
    await service.delete_topic(topic_id=topic_id, user_id=user.id)
