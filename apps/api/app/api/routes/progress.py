from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.progress import (
    ProgressOverviewResponse,
    TopicMasteryDetailResponse,
    TopicMasteryItemResponse,
)
from app.services.progress_service import ProgressService
from app.services.recommendation_service import RecommendationService

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("/overview", response_model=ProgressOverviewResponse)
async def get_progress_overview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProgressOverviewResponse:
    """Return dashboard metrics, score trend, single next step, and recent activity."""
    rec_service = RecommendationService(db, settings)
    active_recs = await rec_service.list_recommendations(user_id=user.id)
    top_rec: tuple[uuid.UUID, str, str] | None = None
    if active_recs:
        top = active_recs[0]
        top_rec = (
            top.id,
            top.topic_name,
            f"Mastery is at {round(top.mastery * 100)}% across {top.n_questions} questions.",
        )

    service = ProgressService(db)
    return await service.get_overview(user_id=user.id, top_recommendation=top_rec)


@router.get("/topics", response_model=list[TopicMasteryItemResponse])
async def list_topic_mastery(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TopicMasteryItemResponse]:
    """List mastery scores, labels, sample counts, and trends across the user's topics."""
    service = ProgressService(db)
    return await service.list_topics_progress(user_id=user.id)


@router.get("/topics/{topic_id}", response_model=TopicMasteryDetailResponse)
async def get_topic_mastery_detail(
    topic_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TopicMasteryDetailResponse:
    """Return explainable mastery numbers, recent mistakes, and source passages for a topic."""
    service = ProgressService(db)
    return await service.get_topic_detail(user_id=user.id, topic_id=topic_id)
