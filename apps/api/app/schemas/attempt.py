from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.exam import ExamQuestionPublicResponse


class UpsertAnswerRequest(BaseModel):
    selected_key: Literal["A", "B", "C", "D"] | None = None
    flagged: bool = False
    time_spent_ms: int = Field(default=0, ge=0, le=86_400_000)


class AttemptAnswerStateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    question_id: uuid.UUID
    selected_key: str | None = None
    flagged: bool
    time_spent_ms: int
    answered_at: datetime | None = None


class AttemptDetailResponse(BaseModel):
    id: uuid.UUID
    exam_id: uuid.UUID
    exam_title: str
    exam_mode: str
    status: str
    started_at: datetime
    deadline_at: datetime | None
    submitted_at: datetime | None
    server_now: datetime
    remaining_seconds: int | None
    score: float | None
    max_score: float
    questions: list[ExamQuestionPublicResponse]
    answers: list[AttemptAnswerStateResponse]


class AttemptSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exam_id: uuid.UUID
    status: str
    started_at: datetime
    deadline_at: datetime | None
    submitted_at: datetime | None
    score: float | None
    max_score: float
