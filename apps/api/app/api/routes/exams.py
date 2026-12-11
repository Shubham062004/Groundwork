from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.deps import get_current_user, get_db, require_csrf
from app.core.rate_limit import EXAM_GENERATION_RATE_LIMIT, rate_limit_by_user
from app.models.user import User
from app.schemas.exam import (
    CreateExamRequest,
    ExamDetailResponse,
    ExamListResponse,
    ExamResponse,
    ExamStatusResponse,
)
from app.services.exam_service import ExamService

router = APIRouter(prefix="/exams", tags=["exams"])


@router.post(
    "",
    response_model=ExamResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(require_csrf),
        Depends(rate_limit_by_user(EXAM_GENERATION_RATE_LIMIT)),
    ],
)
async def create_exam(
    payload: CreateExamRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExamResponse:
    """Create an exam and enqueue background MCQ generation."""
    service = ExamService(db, settings)
    return await service.create_exam(user_id=user.id, payload=payload)


@router.get("", response_model=ExamListResponse)
async def list_exams(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExamListResponse:
    """List exams owned by the current user with cursor pagination."""
    service = ExamService(db, settings)
    return await service.list_exams(user_id=user.id, cursor=cursor, limit=limit)


@router.get("/{exam_id}", response_model=ExamDetailResponse)
async def get_exam(
    exam_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExamDetailResponse:
    """Get exam preview and active questions (never exposing answer keys)."""
    service = ExamService(db, settings)
    return await service.get_exam_detail(exam_id=exam_id, user_id=user.id)


@router.get("/{exam_id}/status", response_model=ExamStatusResponse)
async def get_exam_status(
    exam_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExamStatusResponse:
    """Poll exam generation progress and generation report."""
    service = ExamService(db, settings)
    return await service.get_exam_status(exam_id=exam_id, user_id=user.id)
