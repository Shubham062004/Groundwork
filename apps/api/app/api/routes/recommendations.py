from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.deps import get_current_user, get_db, require_csrf
from app.core.rate_limit import EXAM_GENERATION_RATE_LIMIT, rate_limit_by_user
from app.models.user import User
from app.schemas.exam import ExamResponse
from app.schemas.recommendation import (
    RecommendationPracticeRequest,
    RecommendationResponse,
)
from app.services.recommendation_service import RecommendationService

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("", response_model=list[RecommendationResponse])
async def list_recommendations(
    include_completed: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[RecommendationResponse]:
    """Return up to 3 active evidence-based recommendations with 3 review passages each."""
    service = RecommendationService(db, settings)
    return await service.list_recommendations(
        user_id=user.id,
        include_completed=include_completed,
    )


@router.post(
    "/{recommendation_id}/dismiss",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def dismiss_recommendation(
    recommendation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Dismiss an active topic recommendation."""
    service = RecommendationService(db, settings)
    await service.dismiss_recommendation(recommendation_id=recommendation_id, user_id=user.id)


@router.post(
    "/{recommendation_id}/practice",
    response_model=ExamResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(require_csrf),
        Depends(rate_limit_by_user(EXAM_GENERATION_RATE_LIMIT)),
    ],
)
async def generate_practice_exam(
    recommendation_id: uuid.UUID,
    payload: RecommendationPracticeRequest = Body(default_factory=RecommendationPracticeRequest),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExamResponse:
    """Generate a 5-10 question practice exam weighted 70% to the weak topic and 30% review."""
    service = RecommendationService(db, settings)
    return await service.create_practice_exam(
        recommendation_id=recommendation_id,
        user_id=user.id,
        question_count=payload.question_count,
        duration_minutes=payload.duration_minutes,
    )
