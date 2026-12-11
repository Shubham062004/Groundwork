from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, get_db, require_csrf
from app.models.user import User
from app.schemas.attempt import (
    AttemptAnswerStateResponse,
    AttemptDetailResponse,
    AttemptResultResponse,
    AttemptSummaryResponse,
    UpsertAnswerRequest,
)
from app.services.attempt_service import AttemptService

router = APIRouter(tags=["attempts"])


@router.post(
    "/exams/{exam_id}/attempts",
    response_model=AttemptDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def start_attempt(
    exam_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AttemptDetailResponse:
    """Start a new attempt or resume an existing in-progress attempt for a published exam."""
    service = AttemptService(db)
    return await service.start_or_resume_attempt(exam_id=exam_id, user_id=user.id)


@router.get("/attempts/{attempt_id}", response_model=AttemptDetailResponse)
async def get_attempt(
    attempt_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AttemptDetailResponse:
    """Get active attempt state, server-authoritative remaining seconds, and saved answers."""
    service = AttemptService(db)
    return await service.get_attempt(attempt_id=attempt_id, user_id=user.id)


@router.put(
    "/attempts/{attempt_id}/answers/{question_id}",
    response_model=AttemptAnswerStateResponse,
    dependencies=[Depends(require_csrf)],
)
async def upsert_attempt_answer(
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    payload: UpsertAnswerRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AttemptAnswerStateResponse:
    """Idempotently save a selected option, review flag, and time spent for a question."""
    service = AttemptService(db)
    return await service.upsert_answer(
        attempt_id=attempt_id,
        question_id=question_id,
        user_id=user.id,
        payload=payload,
    )


@router.get("/exams/{exam_id}/attempts", response_model=list[AttemptSummaryResponse])
async def list_exam_attempts(
    exam_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AttemptSummaryResponse]:
    """List past and active attempts for an exam owned by the current user."""
    service = AttemptService(db)
    return await service.list_attempts_for_exam(exam_id=exam_id, user_id=user.id)


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=AttemptResultResponse,
    dependencies=[Depends(require_csrf)],
)
async def submit_attempt(
    attempt_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AttemptResultResponse:
    """Finalize and deterministically score an exam attempt."""
    service = AttemptService(db)
    return await service.submit_attempt(attempt_id=attempt_id, user_id=user.id)


@router.get("/attempts/{attempt_id}/result", response_model=AttemptResultResponse)
async def get_attempt_result(
    attempt_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AttemptResultResponse:
    """Return scored attempt breakdown, explanations, and snapshot sources."""
    service = AttemptService(db)
    return await service.get_attempt_result(attempt_id=attempt_id, user_id=user.id)
